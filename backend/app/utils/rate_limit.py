"""Rate limiting."""

import asyncio
import time
from collections import defaultdict, deque


class RateLimiter:
    """Spaces calls at least `interval` seconds apart, across concurrent tasks.

    A call with a higher `cost` keeps the next one away for that many intervals.
    """

    def __init__(self, interval: float) -> None:
        self._interval = interval
        self._next_slot = 0.0

    async def wait(self, cost: int = 1) -> None:
        # No await between read and write, so each task reserves its own slot.
        now = time.monotonic()
        slot = max(now, self._next_slot)
        self._next_slot = slot + self._interval * cost
        if slot > now:
            await asyncio.sleep(slot - now)


class HostRateLimiter:
    """One RateLimiter per host."""

    def __init__(self, interval: float) -> None:
        self._limiters: defaultdict[str, RateLimiter] = defaultdict(lambda: RateLimiter(interval))

    async def wait(self, host: str) -> None:
        await self._limiters[host].wait()


class WindowLimiter:
    """Refuses calls above `limit` in any period of `seconds`, instead of delaying them."""

    def __init__(self, limit: int, seconds: float) -> None:
        self._limit = limit
        self._seconds = seconds
        self._calls: deque[float] = deque()

    def allow(self) -> bool:
        now = time.monotonic()
        while self._calls and self._calls[0] <= now - self._seconds:
            self._calls.popleft()
        if len(self._calls) >= self._limit:
            return False
        self._calls.append(now)
        return True
