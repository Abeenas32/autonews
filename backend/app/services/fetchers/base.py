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


class Fetcher(Protocol):
    async def fetch(self, source_url: str) -> list[RawArticle]: ...
