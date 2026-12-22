"""One pipeline run as a LangGraph graph of agents, with a fact check of every summary.

Runs next to run_pipeline (which cron uses) to compare quality, cost and time. The check
adds about one LLM call per article. Needs the agents extra: pip install -e ".[agents]"

Usage: python -m app.pipeline.run_agents [--max-articles N]
"""

import argparse
import asyncio
import logging
import sys

from app.core.config import get_settings
from app.core.db import get_engine, get_session_factory
from app.core.logging import setup_logging
from app.pipeline.agents.run_graph import CountingCallLog, run_agents
from app.services.llm.call_log import DatabaseCallLog
from app.services.llm.factory import llm_router

logger = logging.getLogger(__name__)


async def main(max_articles: int | None) -> int:
    settings = get_settings()
    if max_articles is not None:
        settings = settings.model_copy(update={"pipeline_max_articles": max_articles})
    sessions = get_session_factory()
    log = CountingCallLog(DatabaseCallLog(sessions))
    try:
        async with llm_router(settings, log) as router:
            result, reports = await run_agents(sessions, settings, router, log)
    finally:
        await get_engine().dispose()
    logger.info(
        "Done: %d new articles; %s",
        result.ingest.new_articles,
        ", ".join(f"{count} {outcome}" for outcome, count in result.outcomes.items())
        or "nothing to summarize",
    )
    total = sum(report.seconds for report in reports.values())
    logger.info("Total: %.1f s, %d LLM calls by purpose: %s", total, log.calls, log.by_purpose)
    logger.info("Steps: %s; failed: %s", result.steps, result.failed_steps or "none")
    return 0 if result.ok else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-articles", type=int, help="limit on summaries in this run")
    args = parser.parse_args()
    setup_logging()
    sys.exit(asyncio.run(main(args.max_articles)))
