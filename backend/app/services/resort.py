"""Runs re-sorts in the background, one at a time."""

import asyncio
import logging
from collections.abc import Awaitable, Callable

from app.core.config import get_settings
from app.core.db import get_session_factory
from app.services.categorize import ResortStats, resort_recent
from app.services.llm.call_log import DatabaseCallLog
from app.services.llm.factory import llm_router

logger = logging.getLogger(__name__)


async def run_resort() -> ResortStats:
    sessions = get_session_factory()
    settings = get_settings()
    async with llm_router(settings, DatabaseCallLog(sessions)) as router:
        return await resort_recent(sessions, router, settings)


class ResortRunner:
    """Several triggers during a run cause exactly one more run, with the newest categories."""

    def __init__(self, job: Callable[[], Awaitable[ResortStats]] = run_resort) -> None:
        self._job = job
        self._task: asyncio.Task[None] | None = None
        self._again = False
        self.last_result: ResortStats | None = None

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    def trigger(self) -> None:
        if self.running:
            self._again = True
        else:
            self._task = asyncio.create_task(self._run())

    async def _run(self) -> None:
        while True:
            self._again = False
            try:
                self.last_result = await self._job()
                logger.info("Re-sort finished: %s", self.last_result)
            except Exception:
                self.last_result = None
                logger.exception("Re-sort failed")
            if not self._again:
                return

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)


_runner = ResortRunner()


def get_resort_runner() -> ResortRunner:
    return _runner
