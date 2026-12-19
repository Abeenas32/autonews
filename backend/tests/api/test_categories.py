import httpx
import pytest

from tests.api.conftest import FakeResort, link
from tests.conftest import World


async def test_create_category(api: httpx.AsyncClient, resort: FakeResort) -> None:
    response = await api.post("/categories", json={"name": " Cricket ", "keywords": ["IPL"]})
    assert response.status_code == 201
    assert response.json()["slug"] == "cricket"
    assert resort.triggers == 1
    listed = [c["slug"] for c in (await api.get("/categories")).json()]
    assert listed == ["tech", "sports", "cricket", "other"]


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ({"name": "TECH"}, 409),
        ({"name": "  "}, 422),
        ({"name": "!!!"}, 422),
        ({"name": "Ok", "color": "red"}, 422),
        ({"name": "Ok", "is_fallback": True}, 422),
    ],
)
async def test_create_category_rejects(
    api: httpx.AsyncClient, resort: FakeResort, body: dict[str, object], status: int
) -> None:
    assert (await api.post("/categories", json=body)).status_code == status
    assert resort.triggers == 0


async def test_update_category(api: httpx.AsyncClient, world: World, resort: FakeResort) -> None:
    url = f"/categories/{world.ids['tech']}"
    await api.patch(url, json={"color": "#112233"})
    await api.patch(url, json={"name": "Tech"})  # unchanged
    assert resort.triggers == 0
    updated = (await api.patch(url, json={"name": "Gadgets"})).json()
    assert (updated["name"], updated["slug"], updated["color"]) == ("Gadgets", "tech", "#112233")
    assert resort.triggers == 1
    assert (await api.patch(url, json={"name": "Sports"})).status_code == 409
    assert (await api.patch(url, json={"name": None})).status_code == 422
    assert (await api.patch("/categories/999", json={})).status_code == 404


async def test_delete_moves_orphans_to_the_fallback(api: httpx.AsyncClient, world: World) -> None:
    only_tech = await world.add_summarized()
    both = await world.add_summarized()
    await link(world, only_tech.id, "tech")
    await link(world, both.id, "tech", "sports")
    assert (await api.delete(f"/categories/{world.ids['tech']}")).status_code == 204
    assert await world.slugs_of(only_tech.id) == {"other"}
    assert await world.slugs_of(both.id) == {"sports"}


async def test_fallback_is_protected(api: httpx.AsyncClient, world: World) -> None:
    url = f"/categories/{world.ids['other']}"
    assert (await api.delete(url)).status_code == 409
    assert (await api.patch(url, json={"enabled": False})).status_code == 409


async def test_reorder(api: httpx.AsyncClient, world: World) -> None:
    ids = [world.ids[slug] for slug in ("sports", "other", "tech")]
    assert (await api.put("/categories/order", json={"ids": ids})).status_code == 200
    assert [c["id"] for c in (await api.get("/categories")).json()] == ids
    for bad in (ids[:2], [*ids, ids[0]], [*ids[:2], 999]):
        assert (await api.put("/categories/order", json={"ids": bad})).status_code == 422


async def test_manual_resort(api: httpx.AsyncClient, resort: FakeResort) -> None:
    assert (await api.post("/categories/resort")).status_code == 202
    assert resort.triggers == 1
    assert (await api.get("/categories/resort")).json()["running"] is False
