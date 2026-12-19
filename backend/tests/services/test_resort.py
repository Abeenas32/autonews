import asyncio

from app.services.categorize import ResortStats
from app.services.resort import ResortRunner


async def test_triggers_during_a_resort_cause_one_more_run() -> None:
    release = asyncio.Event()
    runs = 0

    async def job() -> ResortStats:
        nonlocal runs
        runs += 1
        await release.wait()
        if runs == 1:
            raise RuntimeError("a failed run must not block the next one")
        return ResortStats(updated=runs)

    runner = ResortRunner(job)
    runner.trigger()
    await asyncio.sleep(0)
    for _ in range(3):
        runner.trigger()
    assert runner.running
    release.set()
    assert runner._task is not None
    await runner._task
    assert runs == 2
    assert runner.last_result == ResortStats(updated=2)
