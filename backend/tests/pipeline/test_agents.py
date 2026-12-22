from collections.abc import Callable
from typing import Any

import pytest

from app.core.config import Settings
from app.models import Article
from app.pipeline.agents import run_graph
from app.pipeline.agents.article_graph import build_article_graph
from app.pipeline.agents.run_graph import CountingCallLog, run_agents
from app.services.categorize import CategoryMatch
from app.services.check import CheckOutput
from app.services.ingest import IngestStats
from app.services.llm.base import AuthError, LLMUnavailableError
from app.services.llm.router import LLMRouter
from app.services.summarize import Outcome, SummaryOutput
from tests.conftest import FakeProvider, MemoryCallLog, World

MakeRouter = Callable[..., LLMRouter]
OK = CheckOutput(supported=True, unsupported_claims=[])
BAD = CheckOutput(supported=False, unsupported_claims=["won 3-1"])


def summary(headline: str) -> SummaryOutput:
    return SummaryOutput(
        headline=headline,
        intro="Intro.",
        categories=[CategoryMatch(slug="sports", confidence=0.9)],
        tags=["rovers"],
    )


async def run(world: World, router: LLMRouter) -> tuple[Outcome, Article]:
    article = await world.add_article(raw_text="Rovers won 2-1.")
    state = await build_article_graph(world.sessions, router).ainvoke({"article_id": article.id})
    async with world.sessions() as session:
        return state["outcome"], await session.get_one(Article, article.id)


async def test_passing_check(world: World, make_router: MakeRouter) -> None:
    provider = FakeProvider(summary("First"), OK)
    outcome, article = await run(world, make_router(provider))
    assert outcome is Outcome.SUMMARIZED
    assert (article.headline, article.check_status, article.check_note) == ("First", "ok", None)
    assert await world.slugs_of(article.id) == {"sports"}
    assert len(provider.prompts) == 2


async def test_rewrite_fixes_the_summary(world: World, make_router: MakeRouter) -> None:
    provider = FakeProvider(summary("Wrong"), BAD, summary("Right"), OK)
    outcome, article = await run(world, make_router(provider))
    assert (outcome, article.headline, article.check_status) == (Outcome.SUMMARIZED, "Right", "ok")
    rewrite = provider.prompts[2]
    assert "won 3-1" in rewrite.user and "won 3-1" not in rewrite.system


async def test_flags_after_the_second_draft(world: World, make_router: MakeRouter) -> None:
    provider = FakeProvider(summary("Wrong"), BAD, summary("Still wrong"), BAD)
    outcome, article = await run(world, make_router(provider))
    assert outcome is Outcome.FLAGGED
    assert (article.headline, article.check_status, article.check_note) == (
        "Still wrong",
        "flagged",
        "won 3-1",
    )


async def test_invalid_rewrite_keeps_the_first_draft(world: World, make_router: MakeRouter) -> None:
    provider = FakeProvider(summary("Wrong"), BAD, "not json", "still not json")
    outcome, article = await run(world, make_router(provider))
    assert (outcome, article.headline, article.check_status) == (
        Outcome.FLAGGED,
        "Wrong",
        "flagged",
    )


async def test_failed_check_saves_unchecked(world: World, make_router: MakeRouter) -> None:
    provider = FakeProvider(summary("First"), "nope", "nope")
    outcome, article = await run(world, make_router(provider))
    assert (outcome, article.headline, article.check_status) == (
        Outcome.SUMMARIZED,
        "First",
        None,
    )


async def test_invalid_summary_counts_an_attempt(world: World, make_router: MakeRouter) -> None:
    outcome, article = await run(world, make_router(FakeProvider("bad", "bad")))
    assert (outcome, article.summary_attempts, article.headline) == (Outcome.FAILED, 1, None)


async def test_no_provider_stops_without_blame(world: World, make_router: MakeRouter) -> None:
    with pytest.raises(LLMUnavailableError):
        await run(world, make_router(FakeProvider(AuthError("bad key"))))


async def test_whole_run_reports_every_node(
    world: World,
    settings: Settings,
    make_router: MakeRouter,
    call_log: MemoryCallLog,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def no_fetch(*_: Any) -> IngestStats:
        return IngestStats()

    async def nothing(*_: Any) -> int:
        return 0

    monkeypatch.setattr(run_graph, "ingest_all", no_fetch)
    for name in ("embed_articles", "chunk_articles"):
        monkeypatch.setattr(run_graph, name, nothing)
    await world.add_article(raw_text="Rovers won 2-1.")

    log = CountingCallLog(call_log)
    router = make_router(FakeProvider(summary("First"), OK))
    router._log = log  # count this router's calls, as run_agents does in production
    result, reports = await run_agents(world.sessions, settings, router, log)
    assert result.outcomes == {Outcome.SUMMARIZED: 1}
    assert list(reports) == list(run_graph.NODES)
    assert reports["summarizer"].llm_calls == 2
    assert log.by_purpose == {"summarize": 1, "check_summary": 1}
    assert result.ok
