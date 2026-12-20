"""Recreate every vector. Run after changing the embedding provider or model.

Usage: python -m app.pipeline.reembed
"""

import asyncio
import logging
import sys

from sqlalchemy import delete, select, update

from app.core.config import Settings, get_settings
from app.core.db import SessionFactory, get_engine, get_session_factory
from app.core.logging import setup_logging
from app.models import Article, ArticleChunk, Story
from app.services.embed import embedding_text
from app.services.embeddings.base import Embedder
from app.services.embeddings.factory import open_embedder
from app.services.llm.call_log import DatabaseCallLog

logger = logging.getLogger(__name__)


async def reembed(sessions: SessionFactory, embedder: Embedder) -> tuple[int, int]:
    """Returns counts of articles and stories. Keeps stories, their members and ratings.

    Vectors are computed before anything is written and swapped in one transaction, so a
    failure halfway never leaves two models mixed.
    """
    async with sessions() as session:
        articles = (
            await session.execute(
                select(Article.id, Article.headline, Article.intro).where(
                    Article.embedding.is_not(None)
                )
            )
        ).all()
        stories = (await session.execute(select(Story.id, Story.title, Story.summary))).all()

    article_vectors = await embedder.documents(
        [embedding_text(a[1] or "", a[2] or "") for a in articles]
    )
    story_vectors = await embedder.documents([embedding_text(s[1], s[2]) for s in stories])
    async with sessions() as session:
        for article, vector in zip(articles, article_vectors, strict=True):
            await session.execute(
                update(Article)
                .where(Article.id == article.id)
                .values(embedding=vector, embedding_model=embedder.model)
            )
        # From the story text, because old articles may no longer have a vector.
        for story, vector in zip(stories, story_vectors, strict=True):
            await session.execute(update(Story).where(Story.id == story.id).values(centroid=vector))
        # The next pipeline run creates them again, for articles that still have their text.
        await session.execute(delete(ArticleChunk))
        await session.commit()
    return len(articles), len(stories)


async def main(settings: Settings) -> int:
    sessions = get_session_factory()
    try:
        async with open_embedder(settings, DatabaseCallLog(sessions)) as embedder:
            counts = await reembed(sessions, embedder)
    finally:
        await get_engine().dispose()
    logger.info("Embedded %d articles and %d stories again", *counts)
    return 0


if __name__ == "__main__":
    setup_logging()
    sys.exit(asyncio.run(main(get_settings())))
