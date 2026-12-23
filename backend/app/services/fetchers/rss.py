"""RSS / Atom fetcher."""

import calendar
from collections import Counter
from datetime import UTC, datetime
from html.parser import HTMLParser
from typing import Any

import feedparser

from app.services.fetchers.base import FetchError, RawArticle
from app.services.fetchers.http import PoliteClient
from app.services.fetchers.urls import is_public_http_url, strip_tracking

# This many items with the same time means the feed's build time, not the stories'.
SHARED_DATE_LIMIT = 5


class _TextExtractor(HTMLParser):
    _SKIP = frozenset({"script", "style"})
    _BREAK = frozenset({"p", "br", "div", "li", "h1", "h2", "h3", "h4", "blockquote"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skipping = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self._SKIP:
            self._skipping += 1
        elif tag in self._BREAK:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self._SKIP and self._skipping:
            self._skipping -= 1

    def handle_data(self, data: str) -> None:
        if not self._skipping:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    extractor = _TextExtractor()
    extractor.feed(html)
    extractor.close()
    lines = (" ".join(line.split()) for line in "".join(extractor.parts).splitlines())
    return "\n".join(line for line in lines if line)


def _published_at(entry: Any, now: datetime) -> datetime | None:
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if not parsed:
        return None
    try:
        published = datetime.fromtimestamp(calendar.timegm(parsed), tz=UTC)
    except (ValueError, OverflowError, OSError):
        return None
    return min(published, now)  # a wrong future date would pin the item to the top


def _entry_html(entry: Any) -> str:
    bodies = [str(c.get("value", "")) for c in entry.get("content", [])]
    return max([*bodies, str(entry.get("summary", ""))], key=len)


def parse_feed(body: bytes, now: datetime) -> list[RawArticle]:
    """Parse by content, not Content-Type: some publishers label valid RSS as text/html."""
    feed = feedparser.parse(body)
    if not feed.entries and (feed.bozo or not feed.version):
        raise FetchError(f"not a valid feed: {feed.get('bozo_exception', 'unknown format')}")
    articles = []
    dates = Counter(_published_at(entry, now) for entry in feed.entries)
    for entry in feed.entries:
        title = html_to_text(str(entry.get("title", "")))
        link = str(entry.get("link", "")).strip()
        if not title or not is_public_http_url(link):
            continue
        published_at = _published_at(entry, now)
        articles.append(
            RawArticle(
                url=strip_tracking(link),
                title=title,
                text=html_to_text(_entry_html(entry)),
                published_at=published_at or now,
                date_is_reliable=published_at is not None
                and dates[published_at] < SHARED_DATE_LIMIT,
            )
        )
    return articles


class RSSFetcher:
    def __init__(self, client: PoliteClient) -> None:
        self._client = client

    async def fetch(self, source_url: str) -> list[RawArticle]:
        return parse_feed(await self._client.get(source_url), datetime.now(UTC))
