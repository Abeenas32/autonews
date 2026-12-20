import httpx
import pytest


async def test_watchlist(api: httpx.AsyncClient) -> None:
    entry = (await api.post("/watchlist", json={"term": " Nepal ", "kind": "team"})).json()
    assert (entry["term"], entry["kind"]) == ("Nepal", "team")
    assert (
        await api.post("/watchlist", json={"term": "NEPAL", "kind": "topic"})
    ).status_code == 409
    await api.post("/watchlist", json={"term": "apple", "kind": "company"})
    assert [e["term"] for e in (await api.get("/watchlist")).json()] == ["apple", "Nepal"]
    assert (await api.delete(f"/watchlist/{entry['id']}")).status_code == 204
    assert (await api.delete(f"/watchlist/{entry['id']}")).status_code == 404


@pytest.mark.parametrize("body", [{"term": "x", "kind": "team"}, {"term": "Nepal", "kind": "pet"}])
async def test_rejects_bad_entries(api: httpx.AsyncClient, body: dict[str, str]) -> None:
    assert (await api.post("/watchlist", json=body)).status_code == 422
