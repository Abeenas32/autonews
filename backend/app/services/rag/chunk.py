"""Splits articles into overlapping pieces and embeds them."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.core.config import Settings
from app.core.db import SessionFactory
from app.models import Article, ArticleChunk
from app.services.embed import check_model
from app.services.embeddings.base import Embedder

MAX_WORDS = 300
OVERLAP_WORDS = 40
MAX_CHUNKS = 8  # per article; news puts the important part first


def split_text(text: str, max_words: int = MAX_WORDS, overlap: int = OVERLAP_WORDS) -> list[str]:
    """Fill each piece with whole paragraphs; only longer paragraphs are cut.

    Each piece repeats the end of the previous one, so a fact at a border stays findable.
    """
    step = max_words - overlap
    units = []
    for paragraph in text.splitlines():
        words = paragraph.split()
        units += [words[start : start + step] for start in range(0, len(words), step)]

    pieces: list[list[str]] = []
    for unit in units:
        if pieces and len(pieces[-1]) + len(unit) <= max_words:
            pieces[-1] += unit
        else:
            tail = pieces[-1][-overlap:] if pieces and overlap else []
            pieces.append([*tail, *unit])
    return [" ".join(piece) for piece in pieces]


async def chunk_pending(sessions: SessionFactory, embedder: Embedder, settings: Settings) -> int:
    """Returns the number of chunked articles. Saves per article, newest first."""
    await check_model(sessions, embedder.model)
    since = datetime.now(UTC) - timedelta(days=settings.chunk_days)
    async with sessions() as session:
        pending = list(
            await session.scalars(
                select(Article.id)
                .where(
                    Article.summarized_hash.is_not(None),
                    Article.raw_text != "",
                    Article.fetched_at >= since,
                    ~select(ArticleChunk.id).where(ArticleChunk.article_id == Article.id).exists(),
                )
                .order_by(Article.published_at.desc())
            )
        )
    for article_id in pending:
        async with sessions() as session:
            article = await session.get_one(Article, article_id)
            pieces = split_text(article.raw_text)[:MAX_CHUNKS] or [article.intro or ""]
            texts = [f"{article.headline}\n\n{piece}" for piece in pieces]
            await session.commit()  # release the connection while embedding
            vectors = await embedder.documents(texts)
            session.add_all(
                ArticleChunk(article_id=article_id, chunk_index=index, text=text, embedding=vector)
                for index, (text, vector) in enumerate(zip(texts, vectors, strict=True))
            )
            await session.commit()
    return len(pending)
