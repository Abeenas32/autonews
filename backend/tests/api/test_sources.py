import httpx

from tests.conftest import World


async def test_sources(api: httpx.AsyncClient, world: World) -> None:
    url = f"/sources/{world.source_id}"
    changed = (
        await api.patch(url, json={"enabled": False, "default_category_id": world.ids["tech"]})
    ).json()
    assert (changed["enabled"], changed["default_category_id"]) == (False, world.ids["tech"])
    assert (await api.patch(url, json={"default_category_id": 999})).status_code == 422
    cleared = (await api.patch(url, json={"default_category_id": None})).json()
    assert (cleared["enabled"], cleared["default_category_id"]) == (False, None)
    assert len((await api.get("/sources")).json()) == 1
