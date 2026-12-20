"""Removes bulky data that is no longer needed, to stay inside the free database size."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, or_, select, update

from app.core.config import Settings
from app.core.db import SessionFactory
from app.models import Article, ArticleChunk


async def prune(sessions: SessionFactory, settings: Settings) -> None:
    """Keeps every article row: its URL hash prevents fetching the article again."""
    now = datetime.now(UTC)
    async with sessions() as session:
        await session.execute(
            update(Article)
            .where(
                Article.fetched_at < now - timedelta(days=settings.raw_text_days),
                Article.raw_text != "",
                or_(
                    Article.summarized_hash.is_not(None),
                    Article.summary_attempts >= settings.summary_max_attempts,
                ),
            )
            .values(raw_text="")
        )
        # Its story keeps the centroid, and embed_pending skips articles that have a story.
        await session.execute(
            update(Article)
            .where(
                Article.fetched_at < now - timedelta(days=settings.vector_days),
                Article.story_id.is_not(None),
                Article.embedding.is_not(None),
            )
            .values(embedding=None, embedding_model=None)
        )
        await session.execute(
            delete(ArticleChunk).where(
                ArticleChunk.article_id.in_(
                    select(Article.id).where(
                        Article.fetched_at < now - timedelta(days=settings.chunk_days)
                    )
                )
            )
        )
        await session.commit()
