from datetime import UTC, datetime, timedelta

import httpx

from tests.api.conftest import link
from tests.conftest import World


async def test_list_articles(api: httpx.AsyncClient, world: World) -> None:
    now = datetime.now(UTC)
    older = await world.add_summarized(title="Phone 50% off", published_at=now - timedelta(hours=1))
    newer = await world.add_summarized(title="Cup final", published_at=now)
    await world.add_article(title="Not summarized yet")
    await link(world, older.id, "tech")
    await link(world, newer.id, "sports", "tech")

    page = (await api.get("/articles")).json()
    assert page["total"] == 2
    assert [a["id"] for a in page["items"]] == [newer.id, older.id]
    assert page["items"][0]["source"]["name"] == "Test Feed"
    assert [c["slug"] for c in page["items"][0]["categories"]] == ["tech", "sports"]

    async def ids(**params: str | int) -> list[int]:
        response = await api.get("/articles", params=params)
        return [a["id"] for a in response.json()["items"]]

    assert await ids(category="sports") == [newer.id]
    assert await ids(q="PHONE") == [older.id]
    assert await ids(q="%") == [older.id]  # a literal percent sign, not a wildcard
    assert await ids(limit=1, offset=1) == [older.id]
    assert (await api.get("/articles", params={"category": "nope"})).status_code == 404


async def test_get_article(api: httpx.AsyncClient, world: World) -> None:
    done = await world.add_summarized()
    pending = await world.add_article()
    assert (await api.get(f"/articles/{done.id}")).json()["headline"] == done.headline
    assert (await api.get(f"/articles/{pending.id}")).status_code == 404
