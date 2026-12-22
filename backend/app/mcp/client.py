"""The API as the MCP tools see it: GET requests and the chat stream, nothing that writes."""

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.core.config import Settings

# Render's free tier sleeps; waking up takes up to a minute.
TIMEOUT = httpx.Timeout(90, connect=10)


class APIError(Exception):
    """A message the assistant can show as it is: no secrets, no stack traces."""


@dataclass
class ChatAnswer:
    text: str = ""
    sources: list[dict[str, Any]] = field(default_factory=list)


def _check(response: httpx.Response) -> None:
    if response.status_code == 401:
        raise APIError("The news API rejected the token: check API_TOKEN.")
    if response.status_code == 404:
        raise APIError(_detail(response) or "Not found.")
    if response.status_code == 429:
        raise APIError("Too many questions. Wait a minute, then try again.")
    if response.status_code >= 400:
        raise APIError(f"The news API answered {response.status_code}: {_detail(response)}")


def _detail(response: httpx.Response) -> str:
    try:
        detail = response.json().get("detail", "")
    except (ValueError, AttributeError):
        return ""
    return detail if isinstance(detail, str) else ""


def parse_sse(lines: list[str]) -> ChatAnswer:
    """Events: `sources` (first), `text` (parts), then `done` or `error`."""
    answer = ChatAnswer()
    event = ""
    for line in lines:
        if line.startswith("event:"):
            event = line.removeprefix("event:").strip()
        elif line.startswith("data:"):
            data = json.loads(line.removeprefix("data:").strip())
            if event == "sources":
                answer.sources = data
            elif event == "text":
                answer.text += data
            elif event == "error":
                raise APIError(str(data))
    return answer


class NewsAPI:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client

    async def get(self, path: str, **params: str | int | None) -> Any:
        query = {key: value for key, value in params.items() if value is not None}
        try:
            response = await self._client.get(path, params=query)
        except httpx.HTTPError as exc:
            raise APIError(f"The news API is not reachable ({type(exc).__name__}).") from exc
        _check(response)
        return response.json()

    async def ask(self, question: str) -> ChatAnswer:
        lines: list[str] = []
        try:
            async with self._client.stream("POST", "/chat", json={"question": question}) as reply:
                if reply.status_code >= 400:
                    await reply.aread()
                    _check(reply)
                lines = [line async for line in reply.aiter_lines()]
        except httpx.HTTPError as exc:
            raise APIError(f"The news API is not reachable ({type(exc).__name__}).") from exc
        return parse_sse(lines)


@asynccontextmanager
async def open_api(settings: Settings) -> AsyncIterator[NewsAPI]:
    headers = {"User-Agent": "NewsAgent-MCP/0.1"}
    if settings.api_token is not None:
        headers["Authorization"] = f"Bearer {settings.api_token.get_secret_value()}"
    async with httpx.AsyncClient(
        base_url=settings.mcp_api_url, headers=headers, timeout=TIMEOUT
    ) as client:
        yield NewsAPI(client)
