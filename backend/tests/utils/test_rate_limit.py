import asyncio

from app.utils.rate_limit import RateLimiter


async def test_rate_limiter_spaces_concurrent_calls() -> None:
    limiter = RateLimiter(0.05)
    loop = asyncio.get_running_loop()
    started = loop.time()
    await asyncio.gather(*(limiter.wait() for _ in range(4)))
    assert loop.time() - started >= 0.12


async def test_cost_keeps_the_next_call_away_longer() -> None:
    limiter = RateLimiter(0.02)
    loop = asyncio.get_running_loop()
    started = loop.time()
    await limiter.wait(5)
    await limiter.wait()
    assert loop.time() - started >= 0.08
