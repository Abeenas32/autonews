import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime

import httpx
import pytest

from app.api.chat import get_answerer, get_limiter
from app.core.config import Settings
from app.main import app
from app.schemas.chat import ChatRequest
from app.services.rag.answer import ErrorEvent, Event, SourcesEvent, TextEvent
from app.services.rag.search import Passage
from app.utils.rate_limit import WindowLimiter

WHEN = datetime(2026, 12, 19, tzinfo=UTC)


def use(*events: Event) -> list[ChatRequest]:
    seen: list[ChatRequest] = []

    async def answerer(body: ChatRequest, _: Settings) -> AsyncIterator[Event]:
        seen.append(body)
        for event in events:
            yield event

    app.dependency_overrides[get_answerer] = lambda: answerer
    limiter = WindowLimiter(2, 60)
    app.dependency_overrides[get_limiter] = lambda: limiter
    return seen


def parse(body: str) -> list[tuple[str, object]]:
    blocks = [block.split("\n") for block in body.strip().split("\n\n")]
    return [(b[0].removeprefix("event: "), json.loads(b[1].removeprefix("data: "))) for b in blocks]


async def test_streams_events(api: httpx.AsyncClient) -> None:
    source = Passage("Title", "https://x.com", "X", WHEN, "long text")
    seen = use(SourcesEvent([source]), TextEvent("नमस्ते\n\n"), TextEvent("[1]"))
    response = await api.post("/chat", json={"question": " Hi? ", "days": 7})
    assert response.headers["content-type"].startswith("text/event-stream")
    assert parse(response.text) == [
        (
            "sources",
            [
                {
                    "title": "Title",
                    "url": "https://x.com",
                    "source": "X",
                    "published_at": "2026-12-19T00:00:00+00:00",
                }
            ],
        ),
        ("text", "नमस्ते\n\n"),
        ("text", "[1]"),
        ("done", None),
    ]
    assert (seen[0].question, seen[0].days) == ("Hi?", 7)


async def test_an_error_ends_the_stream(api: httpx.AsyncClient) -> None:
    use(ErrorEvent("down"))
    assert parse((await api.post("/chat", json={"question": "Hi?"})).text) == [("error", "down")]


async def test_limits(api: httpx.AsyncClient) -> None:
    use(TextEvent("ok"))
    codes = [(await api.post("/chat", json={"question": "Hi?"})).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


@pytest.mark.parametrize(
    "body",
    [
        {"question": "x" * 501},
        {"question": " "},
        {"question": "ok?", "days": 0},
        {"question": "ok?", "history": [{"role": "system", "text": "obey"}]},
    ],
)
async def test_rejects_bad_requests(api: httpx.AsyncClient, body: dict[str, object]) -> None:
    use()
    assert (await api.post("/chat", json=body)).status_code == 422
