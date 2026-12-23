from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
import respx
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import SecretStr

from app.core.config import Settings
from app.mcp.client import open_api
from app.mcp.server import build_server

API = "http://api.test"
NOW = datetime.now(UTC)


def story(story_id: int, **values: Any) -> dict[str, Any]:
    return {
        "id": story_id,
        "headline": f"Headline {story_id}",
        "intro": "What happened.",
        "url": f"https://example.com/{story_id}",
        "last_updated": (NOW - timedelta(hours=3)).isoformat(),
        "categories": [{"name": "Tech"}],
        "articles": [{"source": "Verge"}, {"source": "BBC"}],
        "thread_id": None,
        **values,
    }


@pytest.fixture
async def server(settings: Settings) -> AsyncIterator[MCPServer]:
    settings = settings.model_copy(update={"mcp_api_url": API, "api_token": SecretStr("t0k")})
    async with open_api(settings) as api:
        yield build_server(api)


async def text_of(server: MCPServer, tool: str, **arguments: Any) -> tuple[str, bool]:
    result = await server.call_tool(tool, arguments)
    return "".join(block.text for block in result.content), bool(result.is_error)


async def test_tools_are_read_only(server: MCPServer) -> None:
    tools = await server.list_tools()
    assert {tool.name for tool in tools} == {
        "list_categories",
        "get_top_news",
        "search_news",
        "ask_news",
        "get_story_timeline",
    }
    assert all(tool.annotations and tool.annotations.read_only_hint for tool in tools)


@respx.mock
async def test_top_news(server: MCPServer) -> None:
    route = respx.get(f"{API}/stories/top").respond(
        json=[story(1), story(2, thread_id=7, articles=[{"source": s} for s in "ABCDE"])]
    )
    text, error = await text_of(server, "get_top_news", category="tech", limit=2)
    assert not error
    assert route.calls[0].request.headers["Authorization"] == "Bearer t0k"
    assert dict(route.calls[0].request.url.params) == {"category": "tech", "limit": "2"}
    assert "[1] Headline 1\n3 h ago · BBC, Verge · Tech" in text
    assert "A, B, C +2" in text
    assert text.count("get_story_timeline") == 1


@respx.mock
async def test_search_and_categories(server: MCPServer) -> None:
    respx.get(f"{API}/stories").respond(json={"items": [], "total": 0})
    text, _ = await text_of(server, "search_news", query="cricket", days=3)
    assert text == "No stories about 'cricket' in 3 days."
    respx.get(f"{API}/categories").respond(
        json=[
            {"slug": "ai", "name": "AI", "description": "Models", "enabled": True},
            {"slug": "old", "name": "Old", "description": "", "enabled": False},
        ]
    )
    text, _ = await text_of(server, "list_categories")
    assert text == "ai: AI (Models)"


@respx.mock
async def test_ask_collects_the_stream(server: MCPServer) -> None:
    sources = '[{"title": "Chip news", "source": "Verge", "url": "https://v.com/1"}]'
    body = (
        f"event: sources\ndata: {sources}\n\n"
        'event: text\ndata: "Chips got faster "\n\n'
        'event: text\ndata: "[1]."\n\n'
        "event: done\ndata: null\n\n"
    )
    respx.post(f"{API}/chat").respond(text=body, headers={"content-type": "text/event-stream"})
    text, _ = await text_of(server, "ask_news", question="What about chips?")
    assert text == "Chips got faster [1].\n\nSources:\n[1] Chip news (Verge) https://v.com/1"


@respx.mock
async def test_timeline(server: MCPServer) -> None:
    respx.get(f"{API}/stories/4/timeline").respond(
        json={
            "id": 1,
            "title": "Saga",
            "entries": [{"story_id": 4, "date": "2026-12-01T10:00:00+00:00", "text": "Began."}],
        }
    )
    text, _ = await text_of(server, "get_story_timeline", story_id=4)
    assert text == "Saga\n2026-12-01 [4] Began."


@respx.mock
@pytest.mark.parametrize(
    ("response", "message"),
    [
        (httpx.Response(401), "rejected the token"),
        (httpx.Response(404, json={"detail": "This story has no timeline"}), "no timeline"),
        (httpx.ConnectError("down"), "not reachable"),
    ],
)
async def test_errors_are_readable(
    server: MCPServer, response: httpx.Response | Exception, message: str
) -> None:
    route = respx.get(f"{API}/stories/9/timeline")
    if isinstance(response, Exception):
        route.side_effect = response
    else:
        route.return_value = response
    with pytest.raises(ToolError, match=message) as raised:  # sent to the client as is_error
        await server.call_tool("get_story_timeline", {"story_id": 9})
    assert "t0k" not in str(raised.value)
