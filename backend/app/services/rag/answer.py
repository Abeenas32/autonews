"""Answers a question with cited sources, as a stream of events."""

import logging
import re
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from app.core.config import Settings
from app.core.db import SessionFactory
from app.models import Article, Story
from app.services.categorize import load_enabled_categories
from app.services.embeddings.base import Embedder
from app.services.llm.base import LLMUnavailableError
from app.services.llm.prompts import render
from app.services.llm.router import LLMRouter
from app.services.rag.plan import Plan, Turn, plan_search
from app.services.rag.rerank import Reranker
from app.services.rag.search import Filters, Passage, search
from app.services.stories import category_id_for, in_category, lead_article, top_stories

logger = logging.getLogger(__name__)

BROAD_STORIES = 10
BROAD_DEFAULT_DAYS = 7
NOTHING_FOUND = "I found nothing about that in your news. Try other words or a longer period."


@dataclass(frozen=True)
class SourcesEvent:
    sources: list[Passage]


@dataclass(frozen=True)
class TextEvent:
    text: str


@dataclass(frozen=True)
class ErrorEvent:
    message: str


Event = SourcesEvent | TextEvent | ErrorEvent

_CITATION = re.compile(r"\s?\[(\d+(?:\s*,\s*\d+)*)\]")
# What could still become a citation when more text arrives.
_UNFINISHED = re.compile(r"(?:\s|\s?\[[\d\s,]{0,20})$")


class CitationFilter:
    """Removes citations of sources that do not exist, while the text is streaming."""

    def __init__(self, source_count: int) -> None:
        self._count = source_count
        self._held = ""

    def _fix(self, match: re.Match[str]) -> str:
        numbers = [int(number) for number in match[1].split(",")]
        valid = [f"[{number}]" for number in numbers if 1 <= number <= self._count]
        space = " " if match[0][0].isspace() else ""
        return space + "".join(valid) if valid else ""

    def feed(self, text: str) -> str:
        text = self._held + text
        unfinished = _UNFINISHED.search(text)
        cut = unfinished.start() if unfinished else len(text)
        self._held = text[cut:]
        return _CITATION.sub(self._fix, text[:cut])

    def finish(self) -> str:
        held, self._held = self._held, ""
        return held


def format_sources(sources: Sequence[Passage]) -> str:
    return "\n\n".join(
        f"[{number}] {source.title} ({source.source}, {source.published_at:%d %B %Y})\n"
        f"{source.text}"
        for number, source in enumerate(sources, start=1)
    )


async def _overview(sessions: SessionFactory, filters: Filters) -> list[Passage]:
    """The top stories. Better than search for "what happened this week?", which names nothing."""
    async with sessions() as session:
        conditions = [Story.articles.any(Article.id.is_not(None))]
        if filters.category:
            category_id = await category_id_for(session, filters.category)
            if category_id is not None:
                conditions.append(in_category(category_id))
        stories = await top_stories(
            session,
            hours=24 * (filters.days or BROAD_DEFAULT_DAYS),
            limit=BROAD_STORIES,
            filters=conditions,
        )
        passages = []
        for story in stories:
            article = lead_article(story)
            passages.append(
                Passage(
                    title=story.title,
                    url=article.url,
                    source=article.source.name,
                    published_at=story.last_updated,
                    text=story.summary,
                )
            )
        return passages


async def find_sources(
    sessions: SessionFactory,
    embedder: Embedder | None,
    reranker: Reranker | None,
    plan: Plan,
    chosen: Filters,
) -> list[Passage]:
    if plan.broad:
        overview = await _overview(sessions, plan.filters)
        if overview:
            return overview
    found = await search(sessions, embedder, reranker, plan.query, plan.filters)
    if not found and plan.filters != chosen:  # the planner may have guessed too narrow
        found = await search(sessions, embedder, reranker, plan.query, chosen)
    return found


async def answer(
    sessions: SessionFactory,
    router: LLMRouter,
    embedder: Embedder | None,
    reranker: Reranker | None,
    settings: Settings,
    question: str,
    history: Sequence[Turn] = (),
    chosen: Filters | None = None,
) -> AsyncIterator[Event]:
    chosen = chosen or Filters()
    today = datetime.now(UTC).astimezone(ZoneInfo(settings.news_time_zone)).date()
    try:
        async with sessions() as session:
            categories = await load_enabled_categories(session)
        plan = await plan_search(router, question, history, chosen, categories, today)
        logger.info("Chat plan: %s, broad=%s", plan.filters, plan.broad)
        sources = await find_sources(sessions, embedder, reranker, plan, chosen)
        yield SourcesEvent(sources)
        if not sources:
            yield TextEvent(NOTHING_FOUND)
            return
        prompt = render(
            "answer_v2",
            today=f"{today:%A}, {today.isoformat()}",
            sources=format_sources(sources),
            # The plan's query resolves words like "it" from earlier turns.
            question=f"{question}\n(Meaning: {plan.query})" if history else question,
        )
        citations = CitationFilter(len(sources))
        async for part in router.stream(prompt, "chat_answer"):
            if text := citations.feed(part):
                yield TextEvent(text)
        if rest := citations.finish():
            yield TextEvent(rest)
    except LLMUnavailableError as exc:
        logger.error("Chat failed: %s", exc)
        yield ErrorEvent("The AI service did not answer. Try again in a minute.")
    except Exception:
        logger.exception("Chat failed")
        yield ErrorEvent("Something went wrong while answering. Check the API log.")
