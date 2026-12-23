from datetime import UTC, datetime, timedelta

import httpx
import pytest

from app.models import StoryThread
from app.services.rank import interest_vector
from tests.conftest import World, vec

NOON = datetime.now(UTC).replace(hour=12, minute=0, second=0, microsecond=0)


async def ids(api: httpx.AsyncClient, path: str = "/stories", **params: str | int) -> list[int]:
    body = (await api.get(path, params=params)).json()
    return [story["id"] for story in (body if isinstance(body, list) else body["items"])]


async def test_story_shows_its_sources(api: httpx.AsyncClient, world: World) -> None:
    trusted = await world.add_source("Trusted", weight=2)
    story = await world.add_story("sports", "tech", source_ids=[world.source_id, trusted])
    [item] = (await api.get("/stories")).json()["items"]
    assert item["coverage_count"] == 2
    assert {a["source"] for a in item["articles"]} == {"Test Feed", "Trusted"}
    assert item["url"] == next(a["url"] for a in item["articles"] if a["source"] == "Trusted")
    assert [c["slug"] for c in item["categories"]] == ["tech", "sports"]
    assert item["rating"] is None
    assert (await api.get(f"/stories/{story.id}")).json() == item
    assert (await api.get("/stories/999")).status_code == 404


async def test_filters(api: httpx.AsyncClient, world: World) -> None:
    phone = await world.add_story("tech", title="Phone 50% off")
    cup = await world.add_story("sports", title="Cup final")
    assert await ids(api, category="sports") == [cup.id]
    assert await ids(api, q="PHONE") == [phone.id]
    assert await ids(api, q="%") == [phone.id]
    assert (await api.get("/stories", params={"category": "nope"})).status_code == 404
    assert (await api.get("/stories", params={"tz": "Mars/Base"})).status_code == 422


async def test_days_come_before_scores(api: httpx.AsyncClient, world: World) -> None:
    sources = [world.source_id, *[await world.add_source(f"S{n}") for n in range(4)]]
    big_yesterday = await world.add_story(last_updated=NOON - timedelta(days=1), source_ids=sources)
    small_today = await world.add_story(last_updated=NOON)
    big_today = await world.add_story(last_updated=NOON - timedelta(minutes=30), source_ids=sources)
    assert await ids(api) == [big_today.id, small_today.id, big_yesterday.id]
    assert await ids(api, limit=1, offset=1) == [small_today.id]


async def test_days_start_in_the_readers_time_zone(api: httpx.AsyncClient, world: World) -> None:
    midnight = NOON.replace(hour=0)
    sources = [world.source_id, *[await world.add_source(f"S{n}") for n in range(4)]]
    big = await world.add_story(last_updated=midnight - timedelta(minutes=30), source_ids=sources)
    small = await world.add_story(last_updated=midnight + timedelta(minutes=30))
    assert await ids(api) == [small.id, big.id]
    assert await ids(api, tz="Asia/Kathmandu") == [big.id, small.id]  # both after midnight there


async def test_ratings_reorder_the_feed(api: httpx.AsyncClient, world: World) -> None:
    cricket = await world.add_story(last_updated=NOON, vector=vec(1, 0.2))
    more_cricket = await world.add_story(last_updated=NOON - timedelta(hours=2), vector=vec(1))
    phones = await world.add_story(last_updated=NOON - timedelta(hours=1), vector=vec(0, 1))
    assert await ids(api) == [cricket.id, phones.id, more_cricket.id]

    url = f"/stories/{cricket.id}/feedback"
    assert (await api.put(url, json={"rating": 1})).status_code == 204
    assert await ids(api) == [cricket.id, more_cricket.id, phones.id]

    await api.put(url, json={"rating": -1})  # replaces the first rating
    assert await ids(api) == [phones.id, more_cricket.id, cricket.id]
    assert cricket.id not in await ids(api, "/stories/top")

    assert (await api.delete(url)).status_code == 204
    assert await ids(api) == [cricket.id, phones.id, more_cricket.id]


@pytest.mark.parametrize("rating", [0, 2, "up"])
async def test_rejects_bad_ratings(api: httpx.AsyncClient, world: World, rating: int | str) -> None:
    story = await world.add_story()
    url = f"/stories/{story.id}/feedback"
    assert (await api.put(url, json={"rating": rating})).status_code == 422
    assert (await api.put("/stories/999/feedback", json={"rating": 1})).status_code == 404


async def test_top_stories_are_recent(api: httpx.AsyncClient, world: World) -> None:
    now = datetime.now(UTC)
    await world.add_story(last_updated=now - timedelta(days=4))
    recent = [(await world.add_story(last_updated=now)).id for _ in range(6)]
    top = await ids(api, "/stories/top")
    assert len(top) == 5
    assert set(top) <= set(recent)


def test_interest_vector() -> None:
    assert interest_vector(None, None) is None
    assert interest_vector([0.0, 2.0], None) == [0.0, 1.0]
    only_disliked = interest_vector(None, [1.0, 0.0])
    assert only_disliked is not None and only_disliked[0] == -1.0


async def test_recent_and_category_filters(api: httpx.AsyncClient, world: World) -> None:
    old = await world.add_story("tech", last_updated=NOON - timedelta(days=10))
    new = await world.add_story("sports", last_updated=datetime.now(UTC))
    assert await ids(api, days=3) == [new.id]
    assert old.id in await ids(api, days=30)
    assert await ids(api, "/stories/top", category="sports") == [new.id]
    assert (await api.get("/stories/top", params={"category": "nope"})).status_code == 404


async def test_timeline(api: httpx.AsyncClient, world: World) -> None:
    async with world.sessions() as session:
        thread = StoryThread(title="Saga")
        session.add(thread)
        await session.commit()
    first = await world.add_story(
        title="Start", last_updated=NOON - timedelta(days=3), thread_id=thread.id
    )
    second = await world.add_story(title="Next", last_updated=NOON, thread_id=thread.id)
    async with world.sessions() as session:
        saved = await session.get_one(StoryThread, thread.id)
        saved.timeline = [{"story_id": first.id, "text": "It began."}]
        await session.commit()
    alone = await world.add_story()

    body = (await api.get(f"/stories/{second.id}/timeline")).json()
    assert body["title"] == "Saga"
    assert [(e["story_id"], e["text"]) for e in body["entries"]] == [
        (first.id, "It began."),
        (second.id, "An intro."),  # not written yet: the summary stands in
    ]
    assert (await api.get(f"/stories/{second.id}")).json()["thread_id"] == thread.id
    assert (await api.get(f"/stories/{alone.id}/timeline")).status_code == 404
    assert (await api.get("/stories/999/timeline")).status_code == 404
