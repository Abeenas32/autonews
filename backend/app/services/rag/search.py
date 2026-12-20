"""Hybrid search: vectors for meaning, full text for names, merged and reranked."""

import logging
from collections import Counter, defaultdict
from collections.abc import Hashable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import TypeVar

from sqlalchemy import ColumnElement, Text, cast, func, select, text
from sqlalchemy.dialects.postgresql import TSQUERY
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import SessionFactory
from app.models import Article, ArticleCategory, ArticleChunk, Category, Source
from app.services.embeddings.base import Embedder, EmbeddingUnavailableError, Vector
from app.services.rag.rerank import Reranker

logger = logging.getLogger(__name__)

K = TypeVar("K", bound=Hashable)

CANDIDATES = 30  # from each search
RERANK_CANDIDATES = 20
RESULTS = 6
MAX_PER_ARTICLE = 2
RRF_K = 60


@dataclass(frozen=True)
class Filters:
    days: int | None = None
    category: str | None = None  # slug


@dataclass(frozen=True)
class Passage:
    """One numbered source of an answer."""

    title: str
    url: str
    source: str
    published_at: datetime
    text: str


def reciprocal_rank_fusion(rankings: Sequence[Sequence[K]], k: int = RRF_K) -> list[K]:
    """Merge rankings by position, because the scores of the searches are not comparable.

    Each ranking adds 1 / (k + position). A larger k rewards agreement between the
    rankings over a first place in just one of them.
    """
    scores: defaultdict[K, float] = defaultdict(float)
    for ranking in rankings:
        for position, item in enumerate(ranking, start=1):
            scores[item] += 1 / (k + position)
    return sorted(scores, key=lambda item: scores[item], reverse=True)


def _conditions(filters: Filters) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = []
    if filters.days is not None:
        since = datetime.now(UTC) - timedelta(days=filters.days)
        conditions.append(Article.published_at >= since)
    if filters.category:
        conditions.append(
            Article.id.in_(
                select(ArticleCategory.article_id)
                .join(Category, Category.id == ArticleCategory.category_id)
                .where(Category.slug == filters.category)
            )
        )
    return conditions


async def vector_search(
    session: AsyncSession, vector: Vector, filters: Filters, limit: int = CANDIDATES
) -> list[int]:
    # Without this, the index returns its nearest rows first and the filters then remove
    # most of them. Iterative scans go on until enough rows pass.
    await session.execute(text("SET LOCAL hnsw.iterative_scan = strict_order"))
    rows = await session.scalars(
        select(ArticleChunk.id)
        .join(Article, Article.id == ArticleChunk.article_id)
        .where(*_conditions(filters))
        .order_by(ArticleChunk.embedding.cosine_distance(vector))
        .limit(limit)
    )
    return list(rows)


async def text_search(
    session: AsyncSession, query: str, filters: Filters, limit: int = CANDIDATES
) -> list[int]:
    # Any word may match. Postgres joins words with AND, which finds nothing for questions.
    terms = cast(
        func.replace(cast(func.plainto_tsquery("english", query), Text), "&", "|"), TSQUERY
    )
    rows = await session.scalars(
        select(ArticleChunk.id)
        .join(Article, Article.id == ArticleChunk.article_id)
        .where(ArticleChunk.tsv.op("@@")(terms), *_conditions(filters))
        .order_by(func.ts_rank_cd(ArticleChunk.tsv, terms, 1).desc(), ArticleChunk.id)
        .limit(limit)
    )
    return list(rows)


async def _load(session: AsyncSession, ids: Sequence[int]) -> list[tuple[int, Passage]]:
    """Article id and source for each chunk id, in the given order."""
    rows = await session.execute(
        select(
            ArticleChunk.id,
            ArticleChunk.article_id,
            ArticleChunk.text,
            Article.headline,
            Article.url,
            Article.published_at,
            Source.name,
        )
        .join(Article, Article.id == ArticleChunk.article_id)
        .join(Source, Source.id == Article.source_id)
        .where(ArticleChunk.id.in_(ids))
    )
    found = {
        row.id: (
            row.article_id,
            Passage(row.headline or "", row.url, row.name, row.published_at, row.text),
        )
        for row in rows
    }
    return [found[chunk_id] for chunk_id in ids if chunk_id in found]


async def search(
    sessions: SessionFactory,
    embedder: Embedder | None,
    reranker: Reranker | None,
    query: str,
    filters: Filters,
    limit: int = RESULTS,
) -> list[Passage]:
    """The best chunks, best first. Works with keywords alone when embedding fails."""
    vector = None
    if embedder is not None:
        try:
            vector = await embedder.query(query)
        except EmbeddingUnavailableError as exc:
            logger.warning("Searching by keywords only: %s", exc)

    async with sessions() as session:
        rankings = [await text_search(session, query, filters)]
        if vector is not None:
            rankings.append(await vector_search(session, vector, filters))
        merged = reciprocal_rank_fusion(rankings)[:RERANK_CANDIDATES]
        candidates = await _load(session, merged)

    if reranker is not None and candidates:
        try:
            scores = await reranker.scores(query, [source.text for _, source in candidates])
        except Exception:  # a missing model must not stop the answer
            logger.exception("Reranking failed, keeping the merged order")
        else:
            order = sorted(range(len(candidates)), key=lambda i: scores[i], reverse=True)
            candidates = [candidates[i] for i in order]

    results: list[Passage] = []
    used: Counter[int] = Counter()
    for article_id, source in candidates:
        if used[article_id] < MAX_PER_ARTICLE:
            used[article_id] += 1
            results.append(source)
    return results[:limit]
