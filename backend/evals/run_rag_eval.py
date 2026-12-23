"""Measures search quality for chat: Recall@5 and MRR of vector, keyword, hybrid and reranked.

The article texts are copyrighted, so they stay in evals/corpus.json, which git ignores.
Create it from the articles in DATABASE_URL, then run the eval in its own database:

    python -m evals.run_rag_eval --export
    python -m evals.run_rag_eval [--provider nvidia|gemini|local]

Uses embedding quota for remote providers; no LLM calls.
"""

import argparse
import asyncio
import json
import os
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from alembic import command
from alembic.config import Config
from pydantic import BaseModel
from sqlalchemy import make_url, select, text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.config import BACKEND_DIR, Settings, get_settings
from app.core.db import SessionFactory, make_engine
from app.models import Article, ArticleChunk, Source
from app.services.embeddings.base import Embedder
from app.services.embeddings.factory import open_embedder
from app.services.fetchers.urls import sha256_hex, url_hash
from app.services.rag.chunk import chunk_pending
from app.services.rag.rerank import LocalReranker
from app.services.rag.search import (
    CANDIDATES,
    RERANK_CANDIDATES,
    Filters,
    reciprocal_rank_fusion,
    text_search,
    vector_search,
)
from evals.run_summary_eval import CollectCalls

HERE = Path(__file__).parent
QUESTIONS = HERE / "rag_questions.json"
CORPUS = HERE / "corpus.json"
EVAL_DATABASE_URL = os.environ.get(
    "EVAL_DATABASE_URL", "postgresql+asyncpg://news:news@127.0.0.1:5433/news_eval"
)


class Question(BaseModel):
    question: str
    expect: list[str]


class Document(BaseModel):
    url: str
    source: str
    title: str
    text: str
    published_at: datetime


async def export(settings: Settings) -> None:
    engine = make_engine(settings.database_url)
    async with engine.connect() as connection:
        rows = await connection.execute(
            select(
                Article.url,
                Source.name,
                Article.title,
                Article.raw_text,
                Article.published_at,
            )
            .join(Source, Source.id == Article.source_id)
            .where(Article.raw_text != "")
            .order_by(Article.id)
        )
        documents = [
            Document(url=r[0], source=r[1], title=r[2], text=r[3], published_at=r[4]).model_dump(
                mode="json"
            )
            for r in rows
        ]
    await engine.dispose()
    CORPUS.write_text(json.dumps(documents, ensure_ascii=False), encoding="utf-8")
    print(f"{len(documents)} articles written to {CORPUS}")


async def create_database() -> None:
    """The eval empties its database, so it never uses any other."""
    url = make_url(EVAL_DATABASE_URL)
    if not (url.database or "").endswith("_eval"):
        raise SystemExit("EVAL_DATABASE_URL must name a database that ends with _eval")
    engine = make_engine(url.set(database="postgres").render_as_string(hide_password=False))
    async with engine.connect() as connection:
        connection = await connection.execution_options(isolation_level="AUTOCOMMIT")
        exists = await connection.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": url.database}
        )
        if not exists:
            await connection.execute(text(f'CREATE DATABASE "{url.database}"'))
    await engine.dispose()


async def load_corpus(sessions: SessionFactory) -> int:
    documents = [Document.model_validate(d) for d in json.loads(CORPUS.read_text(encoding="utf-8"))]
    async with sessions() as session:
        await session.execute(text("TRUNCATE sources, articles RESTART IDENTITY CASCADE"))
        sources = {
            name: Source(name=name, url=f"eval:{name}") for name in {d.source for d in documents}
        }
        session.add_all(sources.values())
        await session.flush()
        session.add_all(
            Article(
                source_id=sources[d.source].id,
                url=d.url,
                url_hash=url_hash(d.url),
                title=d.title,
                raw_text=d.text,
                content_hash=sha256_hex(d.title),
                # The original title stands in for the headline, so no LLM is needed.
                headline=d.title,
                intro="",
                summarized_hash=sha256_hex(d.title),
                published_at=d.published_at,
                fetched_at=datetime.now(UTC),
            )
            for d in documents
        )
        await session.commit()
    return len(documents)


def first_hit(urls: Sequence[str], expected: Sequence[str]) -> int | None:
    """Position of the first expected article, from 1."""
    return next((n for n, url in enumerate(urls, start=1) if url in expected), None)


def report(name: str, hits: Sequence[int | None]) -> str:
    recall = sum(hit is not None and hit <= 5 for hit in hits) / len(hits)
    mrr = sum(1 / hit for hit in hits if hit is not None) / len(hits)
    return f"| {name:<26} | {recall:8.2f} | {mrr:4.2f} |"


async def evaluate(sessions: SessionFactory, embedder: Embedder, questions: list[Question]) -> None:
    reranker = LocalReranker()
    async with sessions() as session:
        rows = await session.execute(
            select(ArticleChunk.id, ArticleChunk.text, Article.url).join(
                Article, Article.id == ArticleChunk.article_id
            )
        )
        chunks = {row.id: (row.text, row.url) for row in rows}

        def urls(ids: Sequence[int]) -> list[str]:
            """Distinct articles in order: two chunks of one article are one result."""
            return list(dict.fromkeys(chunks[chunk_id][1] for chunk_id in ids))

        results: dict[str, list[int | None]] = {}
        misses = []
        for item in questions:
            vector = await embedder.query(item.question)
            by_vector = await vector_search(session, vector, Filters(), CANDIDATES)
            by_text = await text_search(session, item.question, Filters(), CANDIDATES)
            hybrid = reciprocal_rank_fusion([by_text, by_vector])
            top = hybrid[:RERANK_CANDIDATES]
            scores = dict(
                zip(
                    top,
                    await reranker.scores(item.question, [chunks[i][0] for i in top]),
                    strict=True,
                )
            )
            reranked = sorted(top, key=lambda i: scores[i], reverse=True)
            for name, ids in (
                ("Keywords only", by_text),
                ("Vectors only", by_vector),
                ("Hybrid (RRF)", hybrid),
                ("Hybrid + cross-encoder", reranked),
            ):
                results.setdefault(name, []).append(first_hit(urls(ids), item.expect))
            if (hit := results["Hybrid + cross-encoder"][-1]) is None or hit > 5:
                misses.append(f"  {hit}: {item.question}")
    print(f"| {'Search':<26} | Recall@5 | MRR  |\n|{'-' * 28}|{'-' * 10}|{'-' * 6}|")
    for name, hits in results.items():
        print(report(name, hits))
    print("\nNot in the top 5 of the last row:", *misses or ["  none"], sep="\n")


async def main(settings: Settings) -> int:
    questions = [
        Question.model_validate(raw) for raw in json.loads(QUESTIONS.read_text(encoding="utf-8"))
    ]
    engine = make_engine(EVAL_DATABASE_URL)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    async with open_embedder(settings, CollectCalls()) as embedder:
        count = await load_corpus(sessions)
        await chunk_pending(sessions, embedder, settings)
        print(f"{embedder.model}, {count} articles, {len(questions)} questions\n")
        await evaluate(sessions, embedder, questions)
    await engine.dispose()
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", action="store_true", help="write corpus.json and stop")
    parser.add_argument("--provider", choices=["nvidia", "gemini", "local"])
    args = parser.parse_args()
    chosen = get_settings()
    if args.provider:
        chosen = chosen.model_copy(update={"embedding_provider": args.provider})
    if args.export:
        asyncio.run(export(chosen))
        sys.exit()
    if not CORPUS.exists():
        sys.exit("No corpus yet. Run: python -m evals.run_rag_eval --export")
    asyncio.run(create_database())
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.attributes["database_url"] = EVAL_DATABASE_URL
    command.upgrade(config, "head")  # starts its own event loop
    sys.exit(asyncio.run(main(chosen)))
