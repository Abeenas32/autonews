"""Category matching, shared by the summarizer, plus re-sorting of recent articles."""

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from pydantic import field_validator
from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.db import SessionFactory
from app.models import Article, ArticleCategory, Category
from app.services.llm.base import LLMOutputError, LLMSchema, LLMUnavailableError
from app.services.llm.prompts import render
from app.services.llm.router import LLMRouter

logger = logging.getLogger(__name__)

MIN_CONFIDENCE = 0.5
MAX_CATEGORIES = 3


class CategoryMatch(LLMSchema):
    slug: str
    confidence: float

    @field_validator("confidence")
    @classmethod
    def _clamp(cls, value: float) -> float:
        return min(max(value, 0.0), 1.0)


class ItemCategories(LLMSchema):
    item: int
    categories: list[CategoryMatch]


class CategorizeOutput(LLMSchema):
    items: list[ItemCategories]


@dataclass
class ResortStats:
    updated: int = 0
    failed: int = 0


async def load_enabled_categories(session: AsyncSession) -> list[Category]:
    rows = await session.scalars(
        select(Category).where(Category.enabled).order_by(Category.sort_order, Category.id)
    )
    return list(rows)


def describe_categories(categories: Sequence[Category]) -> str:
    """The live category list for prompts. The fallback is what "nothing fits" means."""
    lines = []
    for category in categories:
        if category.is_fallback:
            continue
        line = f"- {category.slug}: {category.name}."
        if category.description:
            line += f" {category.description}"
        if category.keywords:
            line += f" Keywords: {', '.join(category.keywords)}."
        lines.append(" ".join(line.split()))
    return "\n".join(lines) or "(none)"


def resolve_matches(
    matches: Sequence[CategoryMatch], categories: Sequence[Category]
) -> dict[int, float]:
    """Map model output to {category_id: confidence}. Unknown or weak matches are dropped."""
    by_slug = {c.slug: c for c in categories if not c.is_fallback}
    resolved: dict[int, float] = {}
    for match in sorted(matches, key=lambda m: m.confidence, reverse=True):
        category = by_slug.get(match.slug.strip().lower())
        if category and match.confidence >= MIN_CONFIDENCE and len(resolved) < MAX_CATEGORIES:
            resolved.setdefault(category.id, match.confidence)
    if not resolved:
        resolved = {c.id: 1.0 for c in categories if c.is_fallback}
    return resolved


async def replace_categories(
    session: AsyncSession, article_id: int, resolved: dict[int, float]
) -> None:
    await session.execute(delete(ArticleCategory).where(ArticleCategory.article_id == article_id))
    session.add_all(
        ArticleCategory(article_id=article_id, category_id=category_id, confidence=confidence)
        for category_id, confidence in resolved.items()
    )


async def resort_recent(
    sessions: SessionFactory, router: LLMRouter, settings: Settings
) -> ResortStats:
    """Re-categorize recent summarized articles against the current category list."""
    since = datetime.now(UTC) - timedelta(days=settings.resort_days)
    async with sessions() as session:
        categories = await load_enabled_categories(session)
        rows = await session.execute(
            select(Article.id, Article.headline, Article.intro)
            .where(Article.summarized_hash.is_not(None), Article.published_at >= since)
            .order_by(Article.published_at.desc())
        )
        articles = [(row.id, row.headline, row.intro) for row in rows]

    stats = ResortStats()
    size = settings.resort_batch_size
    for start in range(0, len(articles), size):
        batch = articles[start : start + size]
        prompt = render(
            "categorize_v1",
            categories=describe_categories(categories),
            items="\n\n".join(
                f"Item {number}\n{headline}\n{intro}"
                for number, (_, headline, intro) in enumerate(batch, start=1)
            ),
        )
        try:
            output = await router.complete(prompt, CategorizeOutput, "categorize")
            # Articles the model skipped or misnumbered keep their old categories.
            answers = {a.item: a.categories for a in output.items if 1 <= a.item <= len(batch)}
            async with sessions() as session:
                for number, matches in answers.items():
                    await replace_categories(
                        session, batch[number - 1][0], resolve_matches(matches, categories)
                    )
                await session.commit()
        except LLMUnavailableError as exc:
            logger.error("Re-sort stopped: %s", exc)
            stats.failed += len(articles) - start
            break
        except (LLMOutputError, SQLAlchemyError) as exc:
            # SQLAlchemyError: for example, a category was deleted during the call.
            logger.warning("Re-sort batch failed: %s", exc)
            stats.failed += len(batch)
        else:
            stats.updated += len(answers)
            stats.failed += len(batch) - len(answers)
    return stats
