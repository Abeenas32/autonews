from collections.abc import Callable
from datetime import UTC, datetime

import respx

from app.core.config import Settings
from app.models import Source
from app.pipeline.run_pipeline import run, summarize_pending
from app.services.llm.base import AuthError
from app.services.llm.router import LLMRouter
from app.services.summarize import Outcome
from tests.conftest import FakeProvider, World

MakeRouter = Callable[..., LLMRouter]


async def test_run_stops_when_no_provider_is_left(
    world: World, make_router: MakeRouter, settings: Settings
) -> None:
    for _ in range(10):
        await world.add_article()
    one_worker = settings.model_copy(update={"pipeline_concurrency": 1})
    router = make_router(FakeProvider(AuthError("401")))
    outcomes, unavailable = await summarize_pending(world.sessions, router, one_worker)
    assert unavailable
    assert outcomes == {Outcome.SKIPPED: 1}


@respx.mock
async def test_fetching_is_idempotent_and_survives_a_broken_source(
    world: World, settings: Settings
) -> None:
    published = datetime.now(UTC).strftime("%a, %d %b %Y %H:%M:%S GMT")
    items = "".join(
        f"<item><title>T{n}</title><link>https://example.com/s{n}</link>"
        f"<description>{'text ' * 200}</description><pubDate>{published}</pubDate></item>"
        for n in range(3)
    )
    respx.get("https://example.com/feed").respond(
        text=f'<rss version="2.0"><channel><title>T</title>{items}</channel></rss>'
    )
    respx.get("https://broken.example.com/feed").respond(500)
    async with world.sessions() as session:
        session.add(Source(name="Broken", url="https://broken.example.com/feed"))
        await session.commit()

    first = await run(world.sessions, settings)
    assert (first.ingest.sources_ok, first.ingest.sources_failed) == (1, 1)
    assert first.ingest.new_articles == 3
    assert first.llm_unavailable and not first.ok  # no keys configured

    assert (await run(world.sessions, settings)).ingest.new_articles == 0
