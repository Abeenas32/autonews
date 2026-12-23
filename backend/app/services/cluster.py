"""Groups articles about the same event into stories and writes merged summaries."""

import logging
from dataclasses import dataclass
from datetime import timedelta

from pgvector.sqlalchemy import HALFVEC
from pydantic import field_validator
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.db import SessionFactory
from app.models import Article, Source, Story
from app.models.article import EMBEDDING_DIMENSIONS
from app.services.llm.base import LLMOutputError, LLMSchema
from app.services.llm.prompts import render
from app.services.llm.router import LLMRouter

logger = logging.getLogger(__name__)

# One source rarely reports the same event twice; similar pieces are usually new events,
# such as the next match of a tournament. So they must be closer to be merged.
SAME_SOURCE_MARGIN = 0.05
MAX_MERGE_ARTICLES = 8


@dataclass
class ClusterStats:
    new_stories: int = 0
    attached: int = 0


class MergedStory(LLMSchema):
    headline: str
    intro: str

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
        if len(value.split()) > 120:
            raise ValueError("must be at most 80 words")
        return value


def same_event(similarity: float, *, same_source: bool, threshold: float) -> bool:
    """Whether an article belongs to its nearest story.

    A wrong merge hides news, a missed merge only shows it twice, so doubt means no.
    """
    return similarity >= threshold + (SAME_SOURCE_MARGIN if same_source else 0)


async def refresh_story(session: AsyncSession, story_id: int) -> None:
    """Recompute everything that follows from the member articles."""
    row = (
        await session.execute(
            select(
                func.min(Article.published_at),
                func.max(Article.published_at),
                func.count(Article.source_id.distinct()),
                func.avg(Article.embedding, type_=HALFVEC(EMBEDDING_DIMENSIONS)),
            ).where(Article.story_id == story_id)
        )
    ).one()
    await session.execute(
        update(Story)
        .where(Story.id == story_id)
        .values(first_seen=row[0], last_updated=row[1], coverage_count=row[2], centroid=row[3])
    )


async def _place(session: AsyncSession, article_id: int, settings: Settings) -> bool:
    """Put one article into a story. Returns True when that is a new one."""
    article = (
        await session.execute(
            select(
                Article.headline,
                Article.intro,
                Article.source_id,
                Article.published_at,
                Article.embedding,
            ).where(Article.id == article_id)
        )
    ).one()
    window = timedelta(hours=settings.story_window_hours)
    distance = Story.centroid.cosine_distance(article.embedding)
    nearest = (
        await session.execute(
            select(Story.id, (1 - distance).label("similarity"))
            .where(
                Story.centroid.is_not(None),
                Story.last_updated >= article.published_at - window,
                Story.first_seen <= article.published_at + window,
            )
            .order_by(distance)
            .limit(1)
        )
    ).first()

    if nearest is not None:
        same_source = await session.scalar(
            select(Article.id)
            .where(Article.story_id == nearest.id, Article.source_id == article.source_id)
            .limit(1)
        )
        if same_event(
            nearest.similarity,
            same_source=same_source is not None,
            threshold=settings.story_threshold,
        ):
            await session.execute(
                update(Article).where(Article.id == article_id).values(story_id=nearest.id)
            )
            await refresh_story(session, nearest.id)
            return False

    story = Story(
        title=article.headline,
        summary=article.intro,
        first_seen=article.published_at,
        last_updated=article.published_at,
        centroid=article.embedding,
    )
    session.add(story)
    await session.flush()
    await session.execute(update(Article).where(Article.id == article_id).values(story_id=story.id))
    return True


async def cluster_pending(sessions: SessionFactory, settings: Settings) -> ClusterStats:
    """Oldest first and one by one, because each article can change the stories."""
    stats = ClusterStats()
    async with sessions() as session:
        pending = list(
            await session.scalars(
                select(Article.id)
                .where(Article.embedding.is_not(None), Article.story_id.is_(None))
                .order_by(Article.published_at, Article.id)
            )
        )
        for article_id in pending:
            if await _place(session, article_id, settings):
                stats.new_stories += 1
            else:
                stats.attached += 1
            await session.commit()
    return stats


async def merge_summaries(sessions: SessionFactory, router: LLMRouter) -> int:
    """Rewrite stories that gained a source. Returns the number of rewritten stories.

    Stories with one source reuse that article's summary and cost nothing.
    """
    async with sessions() as session:
        pending = (
            await session.execute(
                select(Story.id, Story.coverage_count)
                .where(Story.coverage_count > Story.summarized_coverage)
                .order_by(Story.last_updated.desc())
            )
        ).all()

    merged = 0
    for story_id, coverage in pending:
        async with sessions() as session:
            rows = await session.execute(
                select(Source.name, Article.headline, Article.intro)
                .join(Source, Article.source_id == Source.id)
                .where(Article.story_id == story_id)
                .order_by(Article.published_at.desc())
                .limit(MAX_MERGE_ARTICLES)
            )
            reports = "\n\n".join(
                f"Report {number} ({row.name})\n{row.headline}\n{row.intro}"
                for number, row in enumerate(rows, start=1)
            )
        values: dict[str, object] = {"summarized_coverage": coverage}
        try:
            output = await router.complete(
                render("merge_story_v1", reports=reports), MergedStory, "merge_story"
            )
        except LLMOutputError as exc:
            # Keep the current text; the story gets another chance when it gains a source.
            logger.warning("Story %s not merged: %s", story_id, exc)
        else:
            values |= {"title": output.headline, "summary": output.intro}
            merged += 1
        async with sessions() as session:
            await session.execute(update(Story).where(Story.id == story_id).values(**values))
            await session.commit()
    return merged
