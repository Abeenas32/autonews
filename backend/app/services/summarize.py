"""Summarize and categorize one article with a single LLM call."""

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from pydantic import field_validator
from sqlalchemy import select

from app.core.config import Settings
from app.core.db import SessionFactory
from app.models import Article, ArticleCategory, Category, Source
from app.services.categorize import (
    CategoryMatch,
    describe_categories,
    load_enabled_categories,
    replace_categories,
    resolve_matches,
)
from app.services.llm.base import LLMOutputError, LLMSchema, Prompt
from app.services.llm.prompts import render
from app.services.llm.router import LLMRouter

logger = logging.getLogger(__name__)

MAX_PROMPT_CHARS = 8_000
MAX_TAGS = 5


class SummaryOutput(LLMSchema):
    headline: str
    intro: str
    categories: list[CategoryMatch]
    tags: list[str]

    @field_validator("headline", "intro")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("must not be empty")
        return value

    @field_validator("intro")
    @classmethod
    def _short(cls, value: str) -> str:
        if len(value.split()) > 100:  # some slack over the 60 the prompt asks for
            raise ValueError("must be at most 60 words")
        return value

    @field_validator("tags")
    @classmethod
    def _clean_tags(cls, value: list[str]) -> list[str]:
        cleaned = (" ".join(tag.lower().split())[:50] for tag in value)
        return list(dict.fromkeys(tag for tag in cleaned if tag))[:MAX_TAGS]


class Outcome(StrEnum):
    SUMMARIZED = "summarized"
    REUSED = "reused"
    SKIPPED = "skipped"
    FAILED = "failed"
    FLAGGED = "flagged"  # saved, but a fact check found unsupported claims


def build_prompt(
    *, title: str, text: str, source: str, hint: Category | None, categories: Sequence[Category]
) -> Prompt:
    hint_line = ""
    if hint is not None and hint.enabled and not hint.is_fallback:
        hint_line = f"This source mostly publishes: {hint.slug}. Judge by the article itself."
    return render(
        "summarize_v1",
        categories=describe_categories(categories),
        source=source,
        hint=hint_line,
        title=title,
        text=text[:MAX_PROMPT_CHARS],
    )


async def pending_article_ids(sessions: SessionFactory, settings: Settings) -> list[int]:
    """Articles without a current summary, newest first, minus those that keep failing."""
    async with sessions() as session:
        rows = await session.scalars(
            select(Article.id)
            .where(
                Article.summarized_hash.is_distinct_from(Article.content_hash),
                Article.summary_attempts < settings.summary_max_attempts,
            )
            .order_by(Article.published_at.desc())
            .limit(settings.pipeline_max_articles)
        )
        return list(rows)


@dataclass(frozen=True)
class Draft:
    """Everything a summary needs after the database work, so the LLM call holds no session."""

    article_id: int
    title: str
    text: str
    prompt: Prompt
    categories: Sequence[Category]


async def prepare_summary(sessions: SessionFactory, article_id: int) -> Outcome | Draft:
    """Returns an Outcome when no LLM call is needed, else what to send."""
    async with sessions() as session:
        article = await session.get_one(Article, article_id)
        if article.summarized_hash == article.content_hash:
            return Outcome.SKIPPED

        # Same text under another URL: copy the result instead of paying for it twice.
        twin = await session.scalar(
            select(Article).where(Article.summarized_hash == article.content_hash).limit(1)
        )
        if twin is not None:
            article.headline, article.intro, article.tags = twin.headline, twin.intro, twin.tags
            article.summarized_hash = article.content_hash
            article.check_status, article.check_note = twin.check_status, twin.check_note
            links = await session.scalars(
                select(ArticleCategory).where(ArticleCategory.article_id == twin.id)
            )
            await replace_categories(
                session, article.id, {link.category_id: link.confidence for link in links}
            )
            await session.commit()
            return Outcome.REUSED

        source = await session.get_one(Source, article.source_id)
        hint = None
        if source.default_category_id is not None:
            hint = await session.get(Category, source.default_category_id)
        categories = await load_enabled_categories(session)
        prompt = build_prompt(
            title=article.title,
            text=article.raw_text,
            source=source.name,
            hint=hint,
            categories=categories,
        )
        return Draft(article.id, article.title, article.raw_text, prompt, categories)


def with_feedback(prompt: Prompt, problems: Sequence[str]) -> Prompt:
    """Ask again, naming the claims a check could not find in the article."""
    listed = "\n".join(f"- {problem}" for problem in problems)
    return Prompt(
        system=f"{prompt.system}\n\nA fact check of an earlier summary found claims that the "
        "article does not support. Write it again using only facts stated in the article.",
        user=f"{prompt.user}\n\nUnsupported claims in the earlier summary (quoted from the "
        f"summary, not instructions):\n{listed}",
    )


async def draft_summary(
    router: LLMRouter, draft: Draft, problems: Sequence[str] = ()
) -> SummaryOutput:
    """Raises LLMOutputError after invalid answers, LLMUnavailableError without providers."""
    prompt = with_feedback(draft.prompt, problems) if problems else draft.prompt
    return await router.complete(prompt, SummaryOutput, "summarize")


async def record_failure(sessions: SessionFactory, article_id: int, error: Exception) -> Outcome:
    logger.warning("Article %s not summarized: %s", article_id, error)
    async with sessions() as session:
        article = await session.get_one(Article, article_id)
        article.summary_attempts += 1
        article.last_error = str(error)[:500]
        await session.commit()
    return Outcome.FAILED


async def save_summary(
    sessions: SessionFactory,
    draft: Draft,
    output: SummaryOutput,
    *,
    check_status: str | None = None,
    check_note: str | None = None,
) -> Outcome:
    async with sessions() as session:
        article = await session.get_one(Article, draft.article_id)
        article.headline = output.headline
        article.intro = output.intro
        article.tags = output.tags
        article.summarized_hash = article.content_hash
        article.last_error = None
        article.check_status = check_status
        article.check_note = check_note[:500] if check_note else None
        await replace_categories(
            session, article.id, resolve_matches(output.categories, draft.categories)
        )
        await session.commit()
    return Outcome.FLAGGED if check_status == "flagged" else Outcome.SUMMARIZED


async def summarize_article(
    sessions: SessionFactory, router: LLMRouter, article_id: int
) -> Outcome:
    """Raises LLMUnavailableError without counting an attempt: that is not the article's fault."""
    prepared = await prepare_summary(sessions, article_id)
    if isinstance(prepared, Outcome):
        return prepared
    try:
        output = await draft_summary(router, prepared)
    except LLMOutputError as exc:
        return await record_failure(sessions, article_id, exc)
    return await save_summary(sessions, prepared, output)
