"""The whole run as a graph of agents:

    Collector → Summarizer (article graph per article) → Clusterer → Ranker → Maintenance

No checkpointer: every step finds its own unfinished work in the database, so a run that
failed halfway resumes by simply running again. Each node logs its time and LLM calls.
"""

import logging
import operator
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph

from app.core.config import Settings
from app.core.db import SessionFactory
from app.pipeline.agents.article_graph import build_article_graph
from app.pipeline.run_pipeline import (
    PipelineResult,
    check_watchlist,
    chunk_articles,
    embed_articles,
    run_step,
    summarize_pending,
)
from app.services.cluster import cluster_pending, merge_summaries
from app.services.fetchers.http import PoliteClient
from app.services.fetchers.rss import RSSFetcher
from app.services.ingest import IngestStats, ingest_all
from app.services.llm.call_log import CallLog, CallRecord
from app.services.llm.router import LLMRouter
from app.services.retention import prune
from app.services.summarize import Outcome
from app.services.timeline import link_pending, write_timelines

logger = logging.getLogger(__name__)

NODES = ("collector", "summarizer", "clusterer", "ranker", "maintenance")


@dataclass
class NodeReport:
    seconds: float
    llm_calls: int
    tokens: int


class RunState(TypedDict):
    # Each node adds its own entry.
    reports: Annotated[dict[str, NodeReport], operator.or_]


@dataclass
class CountingCallLog:
    """Passes records on and keeps totals, so each node can report what it used."""

    inner: CallLog
    calls: int = 0
    tokens: int = 0
    by_purpose: dict[str, int] = field(default_factory=dict)

    async def record(self, call: CallRecord) -> None:
        self.calls += 1
        self.tokens += call.tokens_in + call.tokens_out
        self.by_purpose[call.purpose] = self.by_purpose.get(call.purpose, 0) + 1
        await self.inner.record(call)


@dataclass
class MeasuredNode:
    """A graph node that runs one stage and reports its time and LLM use."""

    name: str
    log: CountingCallLog
    work: Callable[[], Awaitable[None]]

    async def __call__(self, state: RunState) -> RunState:
        started, calls, tokens = time.monotonic(), self.log.calls, self.log.tokens
        await self.work()
        report = NodeReport(
            time.monotonic() - started, self.log.calls - calls, self.log.tokens - tokens
        )
        logger.info(
            "Agent %s: %.1f s, %d LLM calls, %d tokens",
            self.name,
            report.seconds,
            report.llm_calls,
            report.tokens,
        )
        return {"reports": {self.name: report}}


async def run_agents(
    sessions: SessionFactory,
    settings: Settings,
    router: LLMRouter,
    log: CountingCallLog,
) -> tuple[PipelineResult, dict[str, NodeReport]]:
    result = PipelineResult(IngestStats())
    articles = build_article_graph(sessions, router)

    async def collector() -> None:
        async with PoliteClient(settings) as client:
            result.ingest = await ingest_all(
                sessions, client, {"rss": RSSFetcher(client)}, settings
            )

    async def summarize_one(article_id: int) -> Outcome:
        state = await articles.ainvoke({"article_id": article_id})
        outcome: Outcome = state["outcome"]
        return outcome

    async def summarizer() -> None:
        outcomes, unavailable = await summarize_pending(sessions, router, settings, summarize_one)
        result.outcomes, result.llm_unavailable = outcomes, unavailable

    async def clusterer() -> None:
        await run_step(result, "embed", embed_articles(sessions, settings))
        await run_step(result, "cluster", cluster_pending(sessions, settings))
        await run_step(result, "merge", merge_summaries(sessions, router))
        await run_step(result, "threads", link_pending(sessions, settings))
        await run_step(result, "timelines", write_timelines(sessions, router))

    async def ranker() -> None:
        # Ranking itself happens in SQL while reading; what costs work here is alerting.
        await run_step(result, "alerts", check_watchlist(sessions, router, settings))

    async def maintenance() -> None:
        await run_step(result, "chunk", chunk_articles(sessions, settings))
        await run_step(result, "prune", prune(sessions, settings))

    work = dict(zip(NODES, (collector, summarizer, clusterer, ranker, maintenance), strict=True))
    graph: StateGraph[RunState, None, RunState, RunState] = StateGraph(RunState)
    for name in NODES:
        graph.add_node(name, MeasuredNode(name, log, work[name]))
    for start, end in zip((START, *NODES), (*NODES, END), strict=True):
        graph.add_edge(start, end)
    final = await graph.compile().ainvoke({"reports": {}})
    return result, final["reports"]
