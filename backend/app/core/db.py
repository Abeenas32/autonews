"""Async database engine and sessions."""

from collections.abc import AsyncIterator
from functools import lru_cache
from uuid import uuid4

from sqlalchemy import make_url
from sqlalchemy.engine import URL
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings

SessionFactory = async_sessionmaker[AsyncSession]


def normalize_database_url(raw: str) -> URL:
    """Accept the plain URL Supabase shows and adapt it to asyncpg."""
    url = make_url(raw)
    if url.drivername in ("postgres", "postgresql"):
        url = url.set(drivername="postgresql+asyncpg")
    sslmode = url.query.get("sslmode")
    if sslmode is not None:  # asyncpg calls this option "ssl"
        url = url.difference_update_query(["sslmode"]).update_query_dict({"ssl": sslmode})
    return url


def make_engine(raw_url: str) -> AsyncEngine:
    # Poolers such as Supabase's may hand each transaction a different connection,
    # so prepared statements must be neither cached nor share names.
    return create_async_engine(
        normalize_database_url(raw_url),
        pool_pre_ping=True,
        connect_args={
            "statement_cache_size": 0,
            "prepared_statement_cache_size": 0,
            "prepared_statement_name_func": lambda: f"__asyncpg_{uuid4()}__",
        },
    )


@lru_cache
def get_engine() -> AsyncEngine:
    return make_engine(get_settings().database_url)


@lru_cache
def get_session_factory() -> SessionFactory:
    return async_sessionmaker(get_engine(), expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with get_session_factory()() as session:
        yield session
