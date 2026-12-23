"""HTTP handling shared by the providers."""

import json
import re
from collections.abc import AsyncIterator
from typing import Any

import httpx

from app.services.llm.base import AuthError, ProviderError, TransientError


def _retry_after(response: httpx.Response) -> float | None:
    try:
        return float(response.headers["retry-after"])
    except (KeyError, ValueError):
        # Gemini puts it in the error body.
        found = re.search(r'"retryDelay":\s*"(\d+(?:\.\d+)?)s"', response.text)
        return float(found[1]) if found else None


async def post_json(
    client: httpx.AsyncClient, url: str, headers: dict[str, str], body: dict[str, Any]
) -> Any:
    """POST and return the decoded JSON, mapping failures to provider errors."""
    try:
        response = await client.post(url, headers=headers, json=body)
    except httpx.HTTPError as exc:
        raise TransientError(f"{type(exc).__name__}: {exc}") from exc
    if response.is_success:
        try:
            return response.json()
        except ValueError as exc:
            raise TransientError("response is not JSON") from exc
    raise _error(response)


def _error(response: httpx.Response) -> ProviderError:
    message = f"HTTP {response.status_code}: {response.text[:300]}"
    if response.status_code in (401, 403):
        return AuthError(message)
    if response.status_code in (408, 409, 429) or response.status_code >= 500:
        return TransientError(message, _retry_after(response))
    return ProviderError(message)


async def stream_json(
    client: httpx.AsyncClient, url: str, headers: dict[str, str], body: dict[str, Any]
) -> AsyncIterator[Any]:
    """POST and yield the decoded JSON of each server-sent event."""
    try:
        async with client.stream("POST", url, headers=headers, json=body) as response:
            if not response.is_success:
                await response.aread()
                raise _error(response)
            async for line in response.aiter_lines():
                data = line.removeprefix("data:").strip()
                if line.startswith("data:") and data != "[DONE]":
                    yield json.loads(data)
    except httpx.HTTPError as exc:
        raise TransientError(f"{type(exc).__name__}: {exc}") from exc
    except ValueError as exc:
        raise TransientError("stream is not JSON") from exc
