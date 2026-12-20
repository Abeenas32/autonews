"""Embeds summarized articles, so they can be grouped into stories."""

import logging

from sqlalchemy import select, update

from app.core.db import SessionFactory
from app.models import Article
from app.services.embeddings.base import Embedder

logger = logging.getLogger(__name__)


class EmbeddingModelChangedError(Exception):
    """Stored vectors come from another model and cannot be compared with new ones."""


def embedding_text(headline: str, intro: str) -> str:
    return f"{headline}\n{intro}"


async def check_model(sessions: SessionFactory, model: str) -> None:
    async with sessions() as session:
        other = await session.scalar(
            select(Article.embedding_model)
            .where(Article.embedding.is_not(None), Article.embedding_model != model)
            .limit(1)
        )
    if other is not None:
        raise EmbeddingModelChangedError(
            f"Stored vectors come from {other}, but {model} is configured. "
            "Run: python -m app.pipeline.reembed"
        )


async def embed_pending(sessions: SessionFactory, embedder: Embedder) -> int:
    """Returns the number of embedded articles. Saves per batch, so a quota stop loses nothing."""
    await check_model(sessions, embedder.model)
    async with sessions() as session:
        rows = await session.execute(
            select(Article.id, Article.headline, Article.intro)
            .where(
                Article.summarized_hash.is_not(None),
                Article.embedding.is_(None),
                Article.story_id.is_(None),
            )
            .order_by(Article.published_at.desc())
        )
        pending = [(row.id, embedding_text(row.headline, row.intro)) for row in rows]

    for start in range(0, len(pending), embedder.batch_size):
        batch = pending[start : start + embedder.batch_size]
        vectors = await embedder.documents([text for _, text in batch])
        async with sessions() as session:
            for (article_id, _), vector in zip(batch, vectors, strict=True):
                await session.execute(
                    update(Article)
                    .where(Article.id == article_id)
                    .values(embedding=vector, embedding_model=embedder.model)
                )
            await session.commit()
    return len(pending)
