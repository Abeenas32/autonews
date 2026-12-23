from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.core.config import Settings
from app.core.db import SessionFactory
from app.models import Alert, Digest, WatchEntry
from app.services.alerts import ImportanceOutput, mentions, run_alerts, should_notify
from app.services.digest import send_digest
from app.services.llm.router import LLMRouter
from app.services.telegram import Telegram, TelegramError
from tests.conftest import FakeProvider, World, vec

MakeRouter = Callable[..., LLMRouter]


class FakeTelegram(Telegram):
    def __init__(self, fail: bool = False) -> None:
        self.messages: list[str] = []
        self.fail = fail

    async def send(self, html: str) -> None:
        if self.fail:
            raise TelegramError("down")
        self.messages.append(html)


def verdict(*entries: int, importance: int = 5) -> ImportanceOutput:
    return ImportanceOutput(relevant_entries=list(entries), importance=importance, reason="r")


async def watch(world: World, term: str, kind: str = "team", **values: object) -> None:
    async with world.sessions() as session:
        session.add(WatchEntry(term=term, kind=kind, **values))
        await session.commit()


async def alerts(sessions: SessionFactory) -> list[Alert]:
    async with sessions() as session:
        return list(await session.scalars(select(Alert).order_by(Alert.watchlist_id)))


@pytest.mark.parametrize(
    ("term", "text", "expected"),
    [
        ("AI", "New ai model", True),
        ("AI", "Kuwait said", False),
        ("Man City", "Man  City win", True),
        ("C++", "C++ turns 40", True),
        ("Nepal", "Nepal's team", True),
        ("Nepal", "Nepali team", False),
    ],
)
def test_mentions(term: str, text: str, expected: bool) -> None:
    assert mentions(term, text) is expected


@pytest.mark.parametrize(
    ("importance", "kind", "minimum", "expected"),
    [(3, "team", 3, True), (2, "team", 3, False), (3, "topic", 3, False), (5, "topic", 5, True)],
)
def test_should_notify(importance: int, kind: str, minimum: int, expected: bool) -> None:
    assert should_notify(importance, kind, minimum) is expected


async def test_one_message_per_story_and_only_once(
    world: World, make_router: MakeRouter, settings: Settings
) -> None:
    await watch(world, "Arsenal")
    await watch(world, "Rice", "person")
    await world.add_story(title="Arsenal win <2-0> as Rice scores")
    telegram = FakeTelegram()
    router = make_router(FakeProvider(verdict(1, 2)))
    stats = await run_alerts(world.sessions, router, telegram, settings)
    assert (stats.checked, stats.sent) == (1, 1)
    assert "Arsenal, Rice" in telegram.messages[0]
    assert "&lt;2-0&gt;" in telegram.messages[0]

    again = await run_alerts(world.sessions, router, telegram, settings)
    assert (again.checked, again.sent) == (0, 0)  # no second LLM call either

    await watch(world, "win", "topic")  # added later, matches a story already announced
    late = make_router(FakeProvider(verdict(1)))
    assert (await run_alerts(world.sessions, late, telegram, settings)).sent == 0


async def test_unimportant_or_unrelated_stories_stay_silent(
    world: World, make_router: MakeRouter, settings: Settings
) -> None:
    await watch(world, "Arsenal")
    await world.add_story(title="Arsenal rumour", last_updated=datetime.now(UTC))
    await world.add_story(
        title="An arsenal of weapons", last_updated=datetime.now(UTC) - timedelta(hours=1)
    )
    await world.add_story(title="Arsenal, old", last_updated=datetime.now(UTC) - timedelta(days=2))
    telegram = FakeTelegram()
    router = make_router(FakeProvider(verdict(1, importance=1), verdict(importance=5)))
    stats = await run_alerts(world.sessions, router, telegram, settings)
    assert (stats.checked, stats.sent) == (2, 0)
    assert sorted(a.importance for a in await alerts(world.sessions)) == [0, 1]


async def test_failed_sending_is_retried_without_a_new_check(
    world: World, make_router: MakeRouter, settings: Settings
) -> None:
    await watch(world, "Arsenal")
    await world.add_story(title="Arsenal win")
    router = make_router(FakeProvider(verdict(1)))
    with pytest.raises(TelegramError):
        await run_alerts(world.sessions, router, FakeTelegram(fail=True), settings)
    telegram = FakeTelegram()
    assert (await run_alerts(world.sessions, router, telegram, settings)).sent == 1


async def test_topics_match_by_meaning(
    world: World, make_router: MakeRouter, settings: Settings
) -> None:
    await watch(world, "space travel", "topic", embedding=vec(1), embedding_model="m")
    near = await world.add_story(title="Rocket reaches orbit", vector=vec(1, 0.1))
    await world.add_story(title="Bank cuts rates", vector=vec(0, 1))
    router = make_router(FakeProvider(verdict(1)))
    assert (await run_alerts(world.sessions, router, FakeTelegram(), settings)).checked == 1
    assert [a.story_id for a in await alerts(world.sessions)] == [near.id]


async def test_digest_is_grouped_and_sent_once(world: World, settings: Settings) -> None:
    await world.add_story("sports", title="Cup final")
    await world.add_story("tech", title="New phone")
    await world.add_story("tech", title="Old phone", last_updated=datetime(2020, 1, 1, tzinfo=UTC))
    telegram = FakeTelegram()
    assert await send_digest(world.sessions, telegram, settings)
    [message] = telegram.messages
    assert message.index("<b>Tech</b>") < message.index("New phone") < message.index("Cup final")
    assert "Old phone" not in message
    assert not await send_digest(world.sessions, telegram, settings)
    assert await send_digest(world.sessions, telegram, settings, force=True)


async def test_a_failed_digest_is_not_marked_as_sent(world: World, settings: Settings) -> None:
    with pytest.raises(TelegramError):
        await send_digest(world.sessions, FakeTelegram(fail=True), settings)
    async with world.sessions() as session:
        assert (await session.scalars(select(Digest))).all() == []
