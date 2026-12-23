"""Fixtures. Database tests need Postgres: `docker compose up -d`."""

import os
import re
from collections.abc import AsyncIterator, Callable, Sequence
from datetime import UTC, datetime
from itertools import count
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from pydantic import BaseModel
from sqlalchemy import make_url, text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.config import BACKEND_DIR, Settings
from app.core.db import SessionFactory, make_engine
from app.models import Article, ArticleCategory, Category, Source, Story
from app.models.article import EMBEDDING_DIMENSIONS
from app.services.embeddings.base import Embedder, EmbeddingResult, TextKind, Vector
from app.services.fetchers.urls import sha256_hex, url_hash
from app.services.llm.base import Completion, Prompt, StreamPart, TransientError
from app.services.llm.call_log import CallRecord
from app.services.llm.router import LLMRouter, ProviderSlot
from app.utils.rate_limit import RateLimiter

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+asyncpg://news:news@127.0.0.1:5433/news_test"
)

# Tables that reference these are emptied with them.
TABLES = "categories, sources, articles, stories, story_threads, llm_calls, watchlist, digests"


@pytest.fixture
def settings() -> Settings:
    """Defaults only: never uses the developer's API keys."""
    return Settings(
        _env_file=None,
        nvidia_api_key=None,
        gemini_api_key=None,
        groq_api_key=None,
        embedding_provider="nvidia",
        telegram_bot_token=None,
        telegram_chat_id=None,
        api_token=None,
        fetch_min_interval_seconds=0,
    )


@pytest.fixture(scope="session")
def migrated_database() -> str:
    # Tests truncate every table, so make sure this is not a real database.
    assert (make_url(TEST_DATABASE_URL).database or "").endswith("_test")
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.attributes["database_url"] = TEST_DATABASE_URL
    command.upgrade(config, "head")
    return TEST_DATABASE_URL


@pytest.fixture
async def sessions(migrated_database: str) -> AsyncIterator[SessionFactory]:
    engine = make_engine(migrated_database)
    async with engine.begin() as connection:
        await connection.execute(text(f"TRUNCATE {TABLES} RESTART IDENTITY CASCADE"))
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


class World:
    """Three categories and one source, plus helpers to add articles."""

    def __init__(self, sessions: SessionFactory) -> None:
        self.sessions = sessions
        self._numbers = count(1)
        self.ids: dict[str, int] = {}
        self.source_id = 0

    async def setup(self) -> None:
        async with self.sessions() as session:
            categories = [
                Category(name="Tech", slug="tech", sort_order=1),
                Category(name="Sports", slug="sports", sort_order=2),
                Category(name="Other", slug="other", sort_order=3, is_fallback=True),
            ]
            source = Source(name="Test Feed", url="https://example.com/feed")
            session.add_all([*categories, source])
            await session.commit()
            self.ids = {c.slug: c.id for c in categories}
            self.source_id = source.id

    async def add_article(self, **values: Any) -> Article:
        number = next(self._numbers)
        url = values.pop("url", f"https://example.com/{number}")
        title = values.pop("title", f"Title {number}")
        defaults = {
            "source_id": self.source_id,
            "url": url,
            "url_hash": url_hash(url),
            "title": title,
            "raw_text": "Body",
            "content_hash": sha256_hex(title),
            "published_at": datetime.now(UTC),
        }
        article = Article(**{**defaults, **values})
        async with self.sessions() as session:
            session.add(article)
            await session.commit()
        return article

    async def add_summarized(self, **values: Any) -> Article:
        title = values.setdefault("title", f"Story {next(self._numbers)}")
        summary = {"headline": title, "intro": "An intro.", "summarized_hash": sha256_hex(title)}
        return await self.add_article(**{**summary, **values})

    async def add_source(self, name: str, weight: float = 1) -> int:
        async with self.sessions() as session:
            source = Source(name=name, url=f"https://example.com/feed/{name}", weight=weight)
            session.add(source)
            await session.commit()
            return source.id

    async def add_story(self, *slugs: str, vector: Vector | None = None, **values: Any) -> Story:
        """A story with one article, or one per source in `source_ids`."""
        title = values.setdefault("title", f"Story {next(self._numbers)}")
        when = values.setdefault("last_updated", datetime.now(UTC))
        source_ids = values.pop("source_ids", [self.source_id])
        tags = values.pop("tags", [])
        story = Story(
            **{
                "summary": "An intro.",
                "first_seen": when,
                "coverage_count": len(source_ids),
                "centroid": vector,
                **values,
            }
        )
        async with self.sessions() as session:
            session.add(story)
            await session.commit()
        for source_id in source_ids:
            article = await self.add_summarized(
                title=f"{title} ({source_id})",
                source_id=source_id,
                story_id=story.id,
                published_at=when,
                embedding=vector,
                embedding_model="fake-model" if vector else None,
                tags=tags,
            )
            async with self.sessions() as session:
                session.add_all(
                    ArticleCategory(article_id=article.id, category_id=self.ids[s], confidence=1)
                    for s in slugs
                )
                await session.commit()
        return story

    async def slugs_of(self, article_id: int) -> set[str]:
        query = text(
            "SELECT slug FROM categories JOIN article_categories "
            "ON category_id = id WHERE article_id = :id"
        )
        async with self.sessions() as session:
            return set(await session.scalars(query, {"id": article_id}))


@pytest.fixture
async def world(sessions: SessionFactory) -> World:
    world = World(sessions)
    await world.setup()
    return world


class FakeProvider:
    """Plays back a script: strings and models are answers, exceptions are raised."""

    def __init__(self, *script: str | BaseModel | Exception, name: str = "fake") -> None:
        self.name = name
        self.model = f"{name}-model"
        self.script = list(script)
        self.prompts: list[Prompt] = []

    async def generate(self, prompt: Prompt, schema: dict[str, Any]) -> Completion:
        self.prompts.append(prompt)
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        answer = step.model_dump_json() if isinstance(step, BaseModel) else step
        return Completion(text=answer, tokens_in=100, tokens_out=20)

    async def stream(self, prompt: Prompt) -> AsyncIterator[StreamPart]:
        """Streams the next script step word by word. "!" in it breaks the connection."""
        self.prompts.append(prompt)
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        for word in re.findall(r"\S+\s*", str(step)):
            if word.strip() == "!":
                raise TransientError("connection lost")
            yield StreamPart(word)
        yield StreamPart(tokens_in=100, tokens_out=20)


class MemoryCallLog:
    def __init__(self) -> None:
        self.calls: list[CallRecord] = []

    async def record(self, call: CallRecord) -> None:
        self.calls.append(call)


@pytest.fixture
def call_log() -> MemoryCallLog:
    return MemoryCallLog()


@pytest.fixture
def make_router(call_log: MemoryCallLog) -> Callable[..., LLMRouter]:
    def build(*providers: FakeProvider, price: tuple[float, float] = (0, 0)) -> LLMRouter:
        slots = [ProviderSlot(p, RateLimiter(0), price) for p in providers]
        return LLMRouter(slots, call_log, backoff_seconds=0)

    return build


def vec(*values: float) -> Vector:
    """A unit-length test vector that starts with these values."""
    padded = [*values, *([0.0] * (EMBEDDING_DIMENSIONS - len(values)))]
    length = sum(value * value for value in padded) ** 0.5
    return [value / length for value in padded]


class FakeEmbeddings:
    """Looks vectors up by the first line of the text. Exceptions in `errors` are raised first."""

    name = "fake"

    def __init__(
        self,
        vectors: dict[str, Vector],
        errors: tuple[Exception, ...] = (),
        model: str = "fake-model",
    ) -> None:
        self.model = model
        self.vectors = vectors
        self.errors = list(errors)
        self.batches: list[list[str]] = []
        self.kinds: list[TextKind] = []

    async def embed(self, texts: Sequence[str], kind: TextKind) -> EmbeddingResult:
        if self.errors:
            raise self.errors.pop(0)
        self.batches.append(list(texts))
        self.kinds.append(kind)
        default = vec(0, 0, 0, 0, 1)
        return EmbeddingResult([self.vectors.get(t.split("\n")[0], default) for t in texts], 5)


@pytest.fixture
def make_embedder(call_log: MemoryCallLog) -> Callable[..., Embedder]:
    def build(provider: FakeEmbeddings, batch_size: int = 2) -> Embedder:
        return Embedder(
            provider, RateLimiter(0), call_log, batch_size=batch_size, backoff_seconds=0
        )

    return build
