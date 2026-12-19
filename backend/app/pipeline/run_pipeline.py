"""One pipeline run: fetch, extract, summarize, categorize.

Usage: python -m app.pipeline.run_pipeline [--max-articles N]
"""

import argparse
import asyncio
import logging
import sys
from collections import Counter
from dataclasses import dataclass, field

from app.core.config import Settings, get_settings
from app.core.db import SessionFactory, get_engine, get_session_factory
from app.core.logging import setup_logging
from app.services.fetchers.http import PoliteClient
from app.services.fetchers.rss import RSSFetcher
from app.services.ingest import IngestStats, ingest_all
from app.services.llm.base import LLMUnavailableError
from app.services.llm.call_log import DatabaseCallLog
from app.services.llm.factory import llm_router
from app.services.llm.router import LLMRouter
from app.services.summarize import Outcome, pending_article_ids, summarize_article

logger = logging.getLogger(__name__)


@dataclass
class PipelineResult:
    ingest: IngestStats
    outcomes: Counter[Outcome] = field(default_factory=Counter)
    llm_unavailable: bool = False

    @property
    def ok(self) -> bool:
        all_sources_failed = self.ingest.sources_failed > 0 and self.ingest.sources_ok == 0
        return not all_sources_failed and not self.llm_unavailable


async def summarize_pending(
    sessions: SessionFactory, router: LLMRouter, settings: Settings
) -> tuple[Counter[Outcome], bool]:
    """Returns outcome counts and whether the run stopped for lack of a provider."""
    queue = iter(await pending_article_ids(sessions, settings))
    outcomes: Counter[Outcome] = Counter()
    unavailable = False

    async def worker() -> None:
        nonlocal unavailable
        for article_id in queue:  # shared iterator: each worker takes the next article
            try:
                outcomes[await summarize_article(sessions, router, article_id)] += 1
            except LLMUnavailableError as exc:
                outcomes[Outcome.SKIPPED] += 1
                if not router.available:
                    if not unavailable:
                        logger.error("Summarizing stopped: %s", exc)
                    unavailable = True
                    return
            except Exception:
                logger.exception("Article %s failed", article_id)
                outcomes[Outcome.FAILED] += 1

    await asyncio.gather(*(worker() for _ in range(settings.pipeline_concurrency)))
    return outcomes, unavailable


async def run(sessions: SessionFactory, settings: Settings) -> PipelineResult:
    async with PoliteClient(settings) as client:
        ingest = await ingest_all(sessions, client, {"rss": RSSFetcher(client)}, settings)
    async with llm_router(settings, DatabaseCallLog(sessions)) as router:
        outcomes, unavailable = await summarize_pending(sessions, router, settings)
    return PipelineResult(ingest, outcomes, unavailable)


async def main(max_articles: int | None) -> int:
    settings = get_settings()
    if max_articles is not None:
        settings = settings.model_copy(update={"pipeline_max_articles": max_articles})
    try:
        result = await run(get_session_factory(), settings)
    finally:
        await get_engine().dispose()
    logger.info(
        "Done: %d sources ok, %d failed, %d new articles; %s",
        result.ingest.sources_ok,
        result.ingest.sources_failed,
        result.ingest.new_articles,
        ", ".join(f"{count} {outcome}" for outcome, count in result.outcomes.items())
        or "nothing to summarize",
    )
    return 0 if result.ok else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-articles", type=int, help="limit on summaries in this run")
    args = parser.parse_args()
    setup_logging()
    sys.exit(asyncio.run(main(args.max_articles)))
