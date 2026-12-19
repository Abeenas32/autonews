"""Polite HTTP client for feeds and article pages."""

from types import TracebackType
from typing import Self
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx

from app.core.config import Settings
from app.services.fetchers.base import FetchError
from app.utils.rate_limit import HostRateLimiter


class PoliteClient:
    """Adds a User-Agent, timeout, per-host rate limit, size cap and robots.txt check."""

    def __init__(self, settings: Settings) -> None:
        self._user_agent = settings.user_agent
        self._max_bytes = settings.fetch_max_bytes
        self._limiter = HostRateLimiter(settings.fetch_min_interval_seconds)
        self._robots: dict[str, RobotFileParser | None] = {}
        self._client = httpx.AsyncClient(
            headers={"User-Agent": settings.user_agent},
            timeout=settings.fetch_timeout_seconds,
            follow_redirects=True,
        )

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self._client.aclose()

    async def get(self, url: str) -> bytes:
        await self._limiter.wait(urlsplit(url).netloc)
        try:
            async with self._client.stream("GET", url) as response:
                response.raise_for_status()
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body += chunk
                    if len(body) > self._max_bytes:
                        raise FetchError(f"response larger than {self._max_bytes} bytes: {url}")
                return bytes(body)
        except (httpx.HTTPError, httpx.InvalidURL) as exc:
            raise FetchError(f"{type(exc).__name__} for {url}: {exc}") from exc

    async def allowed_by_robots(self, url: str) -> bool:
        """Feeds are published for readers; only article pages need this check."""
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            parser: RobotFileParser | None = RobotFileParser()
            try:
                body = await self.get(f"{origin}/robots.txt")
                assert parser is not None
                parser.parse(body.decode("utf-8", errors="replace").splitlines())
            except FetchError:
                parser = None  # no readable robots.txt: nothing is disallowed
            self._robots[origin] = parser
        rules = self._robots[origin]
        return rules is None or rules.can_fetch(self._user_agent, url)
