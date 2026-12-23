"""Fetch sources and store new articles."""

import asyncio
import logging
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.core.config import Settings
from app.core.db import SessionFactory
from app.models import Article, Source
from app.services.fetchers.base import Fetcher, FetchError, RawArticle
from app.services.fetchers.extract import complete_article
from app.services.fetchers.http import PoliteClient
from app.services.fetchers.urls import sha256_hex, url_hash

logger = logging.getLogger(__name__)


@dataclass
class IngestStats:
    sources_ok: int = 0
    sources_failed: int = 0
    new_articles: int = 0


def select_recent(items: list[RawArticle], settings: Settings) -> dict[str, RawArticle]:
    """Newest items by URL hash, without old entries and in-feed duplicates."""
    cutoff = datetime.now(UTC) - timedelta(days=settings.fetch_max_age_days)
    recent = sorted(
        (item for item in items if item.published_at >= cutoff),
        key=lambda item: item.published_at,
        reverse=True,
    )
    selected: dict[str, RawArticle] = {}
    for item in recent[: settings.fetch_max_items_per_source]:
        selected.setdefault(url_hash(item.url), item)
    return selected


async def ingest_source(
    sessions: SessionFactory,
    client: PoliteClient,
    fetcher: Fetcher,
    source: Source,
    settings: Settings,
) -> int:
    """Returns the number of new articles."""
    items = select_recent(await fetcher.fetch(source.url), settings)
    async with sessions() as session:
        known = set(
            await session.scalars(select(Article.url_hash).where(Article.url_hash.in_(items)))
        )
    new = {key: item for key, item in items.items() if key not in known}
    if not new:
        return 0

    completed = await asyncio.gather(*(complete_article(client, item) for item in new.values()))
    rows = [
        {
            "source_id": source.id,
            "url": item.url,
            "url_hash": key,
            "title": item.title.replace("\x00", ""),
            "raw_text": item.text,
            "content_hash": sha256_hex(f"{item.title}\n{item.text}"),
            "published_at": item.published_at,
        }
        for key, item in zip(new, completed, strict=True)
    ]
    async with sessions() as session:
        # Two feeds can carry the same link at the same time; the unique hash decides.
        inserted = await session.scalars(
            insert(Article)
            .values(rows)
            .on_conflict_do_nothing(index_elements=[Article.url_hash])
            .returning(Article.id)
        )
        count = len(inserted.all())
        await session.commit()
    return count


async def ingest_all(
    sessions: SessionFactory,
    client: PoliteClient,
    fetchers: Mapping[str, Fetcher],
    settings: Settings,
) -> IngestStats:
    async with sessions() as session:
        sources = list(
            await session.scalars(select(Source).where(Source.enabled).order_by(Source.id))
        )

    async def run(source: Source) -> int | None:
        try:
            fetcher = fetchers.get(source.type)
            if fetcher is None:
                raise FetchError(f"no fetcher for type {source.type!r}")
            count = await ingest_source(sessions, client, fetcher, source, settings)
        except FetchError as exc:
            logger.warning("Source %s failed: %s", source.name, exc)
        except Exception:  # one broken source must never stop the others
            logger.exception("Source %s failed", source.name)
        else:
            logger.info("Source %s: %d new", source.name, count)
            return count
        return None

    counts = await asyncio.gather(*(run(source) for source in sources))
    ok = [count for count in counts if count is not None]
    return IngestStats(
        sources_ok=len(ok), sources_failed=len(counts) - len(ok), new_articles=sum(ok)
    )
