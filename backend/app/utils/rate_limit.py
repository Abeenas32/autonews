"""Minimum-interval rate limiting."""

import asyncio
import time
from collections import defaultdict


class RateLimiter:
    """Spaces calls at least `interval` seconds apart, across concurrent tasks."""

    def __init__(self, interval: float) -> None:
        self._interval = interval
        self._next_slot = 0.0

    async def wait(self) -> None:
        # No await between read and write, so each task reserves its own slot.
        now = time.monotonic()
        slot = max(now, self._next_slot)
        self._next_slot = slot + self._interval
        if slot > now:
            await asyncio.sleep(slot - now)


class HostRateLimiter:
    """One RateLimiter per host."""

    def __init__(self, interval: float) -> None:
        self._limiters: defaultdict[str, RateLimiter] = defaultdict(lambda: RateLimiter(interval))

    async def wait(self, host: str) -> None:
        await self._limiters[host].wait()
