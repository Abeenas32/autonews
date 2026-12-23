"""Shared fetcher types."""

from datetime import datetime
from typing import Protocol

from pydantic import BaseModel


class FetchError(Exception):
    """A source or page could not be fetched or parsed."""


class RawArticle(BaseModel):
    """One item from any source, before summarizing."""

    url: str
    title: str
    text: str
    published_at: datetime
    # False when the feed gave no date, or one stamped on many items at once.
    date_is_reliable: bool = True


class Fetcher(Protocol):
    async def fetch(self, source_url: str) -> list[RawArticle]: ...
