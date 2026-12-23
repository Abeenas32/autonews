"""One pipeline run: fetch, extract, summarize, categorize, embed, group into stories,
link stories into timelines, alert, index for chat, prune.

Usage: python -m app.pipeline.run_pipeline [--max-articles N]
"""

import argparse
import asyncio
import logging
import sys
from collections import Counter
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from app.core.config import Settings, get_settings
from app.core.db import SessionFactory, get_engine, get_session_factory
from app.core.logging import setup_logging
from app.services.alerts import AlertStats, embed_topics, run_alerts
from app.services.cluster import cluster_pending, merge_summaries
from app.services.embed import EmbeddingModelChangedError, embed_pending
from app.services.embeddings.base import EmbeddingUnavailableError
from app.services.embeddings.factory import open_embedder
from app.services.fetchers.http import PoliteClient
from app.services.fetchers.rss import RSSFetcher
from app.services.ingest import IngestStats, ingest_all
from app.services.llm.base import LLMUnavailableError
from app.services.llm.call_log import DatabaseCallLog
from app.services.llm.factory import llm_router
from app.services.llm.router import LLMRouter
from app.services.rag.chunk import chunk_pending
from app.services.retention import prune
from app.services.summarize import Outcome, pending_article_ids, summarize_article
from app.services.telegram import TelegramError, open_telegram
from app.services.timeline import link_pending, write_timelines

logger = logging.getLogger(__name__)


# Expected problems: one log line is enough, a traceback adds nothing.
STEP_ERRORS = (
    LLMUnavailableError,
    EmbeddingUnavailableError,
    EmbeddingModelChangedError,
    TelegramError,
)


@dataclass
class PipelineResult:
    ingest: IngestStats
    outcomes: Counter[Outcome] = field(default_factory=Counter)
    llm_unavailable: bool = False
    steps: dict[str, object] = field(default_factory=dict)
    failed_steps: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        all_sources_failed = self.ingest.sources_failed > 0 and self.ingest.sources_ok == 0
        return not (all_sources_failed or self.llm_unavailable or self.failed_steps)


async def summarize_pending(
    sessions: SessionFactory,
    router: LLMRouter,
    settings: Settings,
    summarize: Callable[[int], Awaitable[Outcome]] | None = None,
) -> tuple[Counter[Outcome], bool]:
    """Returns outcome counts and whether the run stopped for lack of a provider.

    `summarize` handles one article; the default is a single summary call.
    """

    async def single_call(article_id: int) -> Outcome:
        return await summarize_article(sessions, router, article_id)

    handle = summarize or single_call
    queue = iter(await pending_article_ids(sessions, settings))
    outcomes: Counter[Outcome] = Counter()
    unavailable = False

    async def worker() -> None:
        nonlocal unavailable
        for article_id in queue:  # shared iterator: each worker takes the next article
            try:
                outcomes[await handle(article_id)] += 1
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


async def run_step(result: PipelineResult, name: str, step: Awaitable[object]) -> bool:
    """Later steps still run after a failure: each picks up whatever work is ready."""
    try:
        result.steps[name] = await step
    except STEP_ERRORS as exc:
        logger.error("Step %s stopped: %s", name, exc)
    except Exception:
        logger.exception("Step %s failed", name)
    else:
        return True
    result.failed_steps.append(name)
    return False


async def check_watchlist(
    sessions: SessionFactory, router: LLMRouter, settings: Settings
) -> AlertStats | str:
    async with open_telegram(settings) as telegram:
        if telegram is None:
            return "Telegram is not set up"
        return await run_alerts(sessions, router, telegram, settings)


async def embed_articles(sessions: SessionFactory, settings: Settings) -> int:
    async with open_embedder(settings, DatabaseCallLog(sessions)) as embedder:
        embedded = await embed_pending(sessions, embedder)
        await embed_topics(sessions, embedder)
        return embedded


async def chunk_articles(sessions: SessionFactory, settings: Settings) -> int:
    async with open_embedder(settings, DatabaseCallLog(sessions)) as embedder:
        return await chunk_pending(sessions, embedder, settings)


async def run(sessions: SessionFactory, settings: Settings) -> PipelineResult:
    async with PoliteClient(settings) as client:
        ingest = await ingest_all(sessions, client, {"rss": RSSFetcher(client)}, settings)
    async with llm_router(settings, DatabaseCallLog(sessions)) as router:
        outcomes, unavailable = await summarize_pending(sessions, router, settings)
        result = PipelineResult(ingest, outcomes, unavailable)
        await run_step(result, "embed", embed_articles(sessions, settings))
        await run_step(result, "cluster", cluster_pending(sessions, settings))
        await run_step(result, "merge", merge_summaries(sessions, router))
        await run_step(result, "threads", link_pending(sessions, settings))
        await run_step(result, "timelines", write_timelines(sessions, router))
        await run_step(result, "alerts", check_watchlist(sessions, router, settings))
    # After everything the feed needs, in case the embedding quota runs out.
    await run_step(result, "chunk", chunk_articles(sessions, settings))
    await run_step(result, "prune", prune(sessions, settings))
    return result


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
    logger.info("Steps: %s; failed: %s", result.steps, result.failed_steps or "none")
    return 0 if result.ok else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-articles", type=int, help="limit on summaries in this run")
    args = parser.parse_args()
    setup_logging()
    sys.exit(asyncio.run(main(args.max_articles)))
