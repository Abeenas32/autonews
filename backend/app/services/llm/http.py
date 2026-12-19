"""HTTP handling shared by the providers."""

from typing import Any

import httpx

from app.services.llm.base import AuthError, ProviderError, TransientError


def _retry_after(response: httpx.Response) -> float | None:
    try:
        return float(response.headers["retry-after"])
    except (KeyError, ValueError):
        return None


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
    message = f"HTTP {response.status_code}: {response.text[:300]}"
    if response.status_code in (401, 403):
        raise AuthError(message)
    if response.status_code in (408, 409, 429) or response.status_code >= 500:
        raise TransientError(message, _retry_after(response))
    raise ProviderError(message)
