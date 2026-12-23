from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.core.config import Settings
from app.core.db import SessionFactory
from app.models import Story, StoryThread
from app.services.llm.router import LLMRouter
from app.services.timeline import (
    TimelineEntry,
    TimelineOutput,
    link_pending,
    normalize_tag,
    same_thread,
    write_timelines,
)
from tests.conftest import FakeProvider, World, vec

NOW = datetime.now(UTC)
SAGA = ["openai", "sam altman"]


def days_ago(days: float) -> datetime:
    return NOW - timedelta(days=days)


async def thread_ids(sessions: SessionFactory) -> list[int | None]:
    async with sessions() as session:
        return list(await session.scalars(select(Story.thread_id).order_by(Story.id)))


async def threads(sessions: SessionFactory) -> list[StoryThread]:
    async with sessions() as session:
        return list(await session.scalars(select(StoryThread).order_by(StoryThread.id)))


def test_clear_cases() -> None:
    """Whatever the exact rule, these must hold."""
    assert same_thread(0.97, shared_tags=3, threshold=0.7)
    assert not same_thread(0.2, shared_tags=0, threshold=0.7)


def test_tags_decide_close_calls() -> None:
    # Above the threshold: two shared names link, one (often just the topic) needs a
    # clearly closer match, and so do untagged stories.
    assert same_thread(0.72, shared_tags=2, threshold=0.7)
    assert not same_thread(0.72, shared_tags=1, threshold=0.7)
    assert not same_thread(0.72, shared_tags=0, threshold=0.7)
    assert same_thread(0.81, shared_tags=0, threshold=0.7)
    # Below the threshold, tags alone never link.
    assert not same_thread(0.65, shared_tags=5, threshold=0.7)


def test_tags_compare_by_name() -> None:
    assert normalize_tag("Travis-Head") == normalize_tag("travis  head") == "travis head"


async def test_links_a_saga_across_days(world: World, settings: Settings) -> None:
    await world.add_story(vector=vec(1, 0.05), last_updated=days_ago(5), tags=SAGA)
    await world.add_story(vector=vec(1, 0.1), last_updated=days_ago(3), tags=SAGA)
    await world.add_story(vector=vec(1, 0.15), last_updated=days_ago(1), tags=SAGA)
    await world.add_story(vector=vec(0, 1), last_updated=days_ago(2), tags=["cricket"])

    stats = await link_pending(world.sessions, settings)
    assert (stats.linked, stats.new_threads) == (2, 1)
    first, second, third, unrelated = await thread_ids(world.sessions)
    assert first is not None and first == second == third
    assert unrelated is None

    again = await link_pending(world.sessions, settings)
    assert (again.linked, again.new_threads) == (0, 0)


async def test_same_day_reports_are_not_chapters(world: World, settings: Settings) -> None:
    # Two reports of one game, hours apart: a missed duplicate, not a saga.
    await world.add_story(vector=vec(1), last_updated=days_ago(0.3), tags=SAGA)
    await world.add_story(vector=vec(1), last_updated=days_ago(0.2), tags=SAGA)
    assert (await link_pending(world.sessions, settings)).linked == 0


async def test_only_looks_inside_the_window(world: World, settings: Settings) -> None:
    await world.add_story(vector=vec(1), last_updated=days_ago(30), tags=SAGA)
    await world.add_story(vector=vec(1), last_updated=days_ago(1), tags=SAGA)
    assert (await link_pending(world.sessions, settings)).linked == 0


async def test_writes_timeline_when_a_story_joins(
    world: World, settings: Settings, make_router: Callable[..., LLMRouter]
) -> None:
    old = await world.add_story(
        vector=vec(1), last_updated=days_ago(4), tags=SAGA, title="Board fires CEO"
    )
    new = await world.add_story(
        vector=vec(1), last_updated=days_ago(1), tags=SAGA, title="CEO returns"
    )
    await link_pending(world.sessions, settings)
    output = TimelineOutput(
        title="OpenAI leadership crisis",
        entries=[
            TimelineEntry(story_id=old.id, text="The board fired the CEO."),
            TimelineEntry(story_id=999, text="Invented."),
            TimelineEntry(story_id=new.id, text="The CEO came back."),
            TimelineEntry(story_id=new.id, text="Repeated."),
        ],
    )
    provider = FakeProvider(output)
    router = make_router(provider)
    assert await write_timelines(world.sessions, router) == 1
    assert f"Story {old.id} (" in provider.prompts[0].user
    assert provider.prompts[0].user.index("Board fires") < provider.prompts[0].user.index(
        "CEO returns"
    )

    [thread] = await threads(world.sessions)
    assert thread.title == "OpenAI leadership crisis"
    assert [e["story_id"] for e in thread.timeline] == [old.id, new.id]
    assert thread.timeline_story_count == 2
    assert await write_timelines(world.sessions, router) == 0  # nothing new: no call


async def test_bad_output_keeps_old_text(
    world: World, settings: Settings, make_router: Callable[..., LLMRouter]
) -> None:
    await world.add_story(vector=vec(1), last_updated=days_ago(4), tags=SAGA, title="First")
    await world.add_story(vector=vec(1), last_updated=days_ago(1), tags=SAGA)
    await link_pending(world.sessions, settings)
    router = make_router(FakeProvider("not json", '{"title": ""}'))
    assert await write_timelines(world.sessions, router) == 0
    [thread] = await threads(world.sessions)
    assert (thread.title, thread.timeline, thread.timeline_story_count) == ("First", [], 2)
