"""Completes feed items from their article page: full text and a trustworthy date."""

import asyncio
import logging
import re
from datetime import UTC, datetime, timedelta

import trafilatura

from app.services.fetchers.base import FetchError, RawArticle
from app.services.fetchers.http import PoliteClient

logger = logging.getLogger(__name__)

MIN_FULL_TEXT_CHARS = 600
MAX_TEXT_CHARS = 20_000

_EXACT_DATE = re.compile(
    r'"datePublished"\s*:\s*"([^"]+)"'
    r'|property="article:published_time"\s+content="([^"]+)"',
    re.IGNORECASE,
)
_URL_DAY = re.compile(r"/(20\d\d)/(\d{1,2})/(\d{1,2})/")


def _exact_date(html: str) -> datetime | None:
    match = _EXACT_DATE.search(html)
    if match is None:
        return None
    try:
        exact = datetime.fromisoformat(match[1] or match[2])
    except ValueError:
        return None
    return exact if exact.tzinfo else exact.replace(tzinfo=UTC)


def _url_day(url: str) -> datetime | None:
    match = _URL_DAY.search(url)
    if match is None:
        return None
    try:
        # Midday UTC is the same calendar day from the Americas to Nepal.
        return datetime(int(match[1]), int(match[2]), int(match[3]), 12, tzinfo=UTC)
    except ValueError:
        return None


def page_date(url: str, html: str) -> datetime | None:
    """Publication time from page metadata, checked against the day in the URL."""
    exact, day = _exact_date(html), _url_day(url)
    if exact and day and abs(exact - day) > timedelta(days=2):
        return day  # some sites leave a sample date in their metadata
    return exact or day


async def complete_article(client: PoliteClient, item: RawArticle) -> RawArticle:
    """Never fails: whatever the page does not provide stays as the feed had it."""
    text, published_at = item.text, item.published_at
    if len(text) < MIN_FULL_TEXT_CHARS or not item.date_is_reliable:
        try:
            if await client.allowed_by_robots(item.url):
                html = (await client.get(item.url)).decode("utf-8", errors="replace")
                extracted = await asyncio.to_thread(trafilatura.extract, html) or ""
                text = max(text, extracted, key=len)
                if not item.date_is_reliable:
                    found = page_date(item.url, html) or published_at
                    published_at = min(found, datetime.now(UTC))
        except FetchError as exc:
            logger.info("Using the feed item as it is: %s", exc)
        except Exception:
            logger.warning("Extraction failed for %s", item.url, exc_info=True)
    # Postgres text cannot hold NUL characters.
    text = text.replace("\x00", "")[:MAX_TEXT_CHARS]
    return item.model_copy(update={"text": text, "published_at": published_at})
