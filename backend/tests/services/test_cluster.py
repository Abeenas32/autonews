from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.core.config import Settings
from app.core.db import SessionFactory
from app.models import Story
from app.services.cluster import MergedStory, cluster_pending, merge_summaries, same_event
from app.services.embeddings.base import Vector
from app.services.llm.router import LLMRouter
from tests.conftest import FakeProvider, World, vec

NOW = datetime.now(UTC)


async def stories(sessions: SessionFactory) -> list[Story]:
    async with sessions() as session:
        return list(await session.scalars(select(Story).order_by(Story.id)))


async def add(world: World, vector: Vector, source_id: int, hours_ago: float = 0) -> None:
    await world.add_summarized(
        embedding=vector,
        embedding_model="fake-model",
        source_id=source_id,
        published_at=NOW - timedelta(hours=hours_ago),
    )


@pytest.mark.parametrize(
    ("similarity", "same_source", "expected"),
    [(0.79, False, False), (0.80, False, True), (0.83, True, False), (0.86, True, True)],
)
def test_same_event(similarity: float, same_source: bool, expected: bool) -> None:
    assert same_event(similarity, same_source=same_source, threshold=0.8) is expected


async def test_groups_the_same_event(world: World, settings: Settings) -> None:
    other = await world.add_source("Other")
    await add(world, vec(1, 0.1), world.source_id, hours_ago=5)
    await add(world, vec(1, 0.2), other, hours_ago=1)
    await add(world, vec(0, 1), other)
    stats = await cluster_pending(world.sessions, settings)
    assert (stats.new_stories, stats.attached) == (2, 1)
    merged, single = await stories(world.sessions)
    assert (merged.coverage_count, single.coverage_count) == (2, 1)
    assert merged.last_updated - merged.first_seen == timedelta(hours=4)

    again = await cluster_pending(world.sessions, settings)
    assert (again.new_stories, again.attached) == (0, 0)


async def test_coverage_counts_sources_not_articles(world: World, settings: Settings) -> None:
    for _ in range(3):
        await add(world, vec(1), world.source_id)
    await cluster_pending(world.sessions, settings)
    [story] = await stories(world.sessions)
    assert story.coverage_count == 1


async def test_old_stories_are_closed(world: World, settings: Settings) -> None:
    other = await world.add_source("Other")
    await add(world, vec(1), world.source_id, hours_ago=72)
    await add(world, vec(1), other)
    assert (await cluster_pending(world.sessions, settings)).new_stories == 2


async def test_merges_only_when_coverage_grew(
    world: World, make_router: Callable[..., LLMRouter]
) -> None:
    other = await world.add_source("Other")
    await world.add_story(title="Single")
    await world.add_story(title="Event", source_ids=[world.source_id, other])
    provider = FakeProvider(MergedStory(headline="Merged", intro="Both."))
    router = make_router(provider)
    assert await merge_summaries(world.sessions, router) == 1
    assert "Report 2" in provider.prompts[0].user
    assert [s.title for s in await stories(world.sessions)] == ["Single", "Merged"]
    assert await merge_summaries(world.sessions, router) == 0


async def test_a_bad_merge_keeps_the_text_and_is_not_repeated(
    world: World, make_router: Callable[..., LLMRouter]
) -> None:
    other = await world.add_source("Other")
    await world.add_story(title="Event", source_ids=[world.source_id, other])
    router = make_router(FakeProvider("no", "no"))
    assert await merge_summaries(world.sessions, router) == 0
    assert await merge_summaries(world.sessions, router) == 0
    assert [s.title for s in await stories(world.sessions)] == ["Event"]
