"""Full article text, for feeds that only carry a snippet."""

import asyncio
import logging

import trafilatura

from app.services.fetchers.base import FetchError
from app.services.fetchers.http import PoliteClient

logger = logging.getLogger(__name__)

MIN_FULL_TEXT_CHARS = 600
MAX_TEXT_CHARS = 20_000


async def full_text(client: PoliteClient, url: str, feed_text: str) -> str:
    """Return the best text available. Never fails: the feed snippet is the fallback."""
    best = feed_text
    if len(feed_text) < MIN_FULL_TEXT_CHARS:
        try:
            if await client.allowed_by_robots(url):
                html = await client.get(url)
                extracted = await asyncio.to_thread(trafilatura.extract, html)
                best = max(feed_text, extracted or "", key=len)
        except FetchError as exc:
            logger.info("Using feed snippet: %s", exc)
        except Exception:
            logger.warning("Text extraction failed for %s", url, exc_info=True)
    # Postgres text cannot hold NUL characters.
    return best.replace("\x00", "")[:MAX_TEXT_CHARS]
