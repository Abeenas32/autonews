"""Sends messages through a Telegram bot."""

import asyncio
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from html import escape

import httpx

from app.core.config import Settings

MAX_MESSAGE_CHARS = 4096
RETRIES = 2
MAX_WAIT_SECONDS = 60.0


class TelegramError(Exception):
    """Sending failed. Never contains the request URL, because the bot token is part of it."""


def link(url: str, text: str) -> str:
    return f'<a href="{escape(url)}">{escape(text)}</a>'


def pack(blocks: Sequence[str], limit: int = MAX_MESSAGE_CHARS) -> list[str]:
    """Join blocks into as few messages as possible, never cutting inside a block.

    A cut could split an HTML tag, and Telegram rejects the whole message then.
    """
    messages: list[str] = []
    for block in blocks:
        if len(block) > limit:
            raise ValueError(f"block of {len(block)} characters does not fit in a message")
        if messages and len(messages[-1]) + 2 + len(block) <= limit:
            messages[-1] += f"\n\n{block}"
        else:
            messages.append(block)
    return messages


def _read_error(response: httpx.Response) -> tuple[str, float | None]:
    try:
        data = response.json()
        retry_after = (data.get("parameters") or {}).get("retry_after")
        return f"HTTP {response.status_code}: {data.get('description', '')}", retry_after
    except (ValueError, AttributeError):
        return f"HTTP {response.status_code}", None


class Telegram:
    def __init__(
        self, token: str, chat_id: str, client: httpx.AsyncClient, backoff_seconds: float = 1.0
    ) -> None:
        self._url = f"https://api.telegram.org/bot{token}/sendMessage"
        self._chat_id = chat_id
        self._client = client
        self._backoff = backoff_seconds

    async def send(self, html: str) -> None:
        body = {
            "chat_id": self._chat_id,
            "text": html,
            "parse_mode": "HTML",
            "link_preview_options": {"is_disabled": True},
        }
        for attempt in range(RETRIES + 1):
            delay = self._backoff * 2**attempt
            try:
                response = await self._client.post(self._url, json=body)
            except httpx.HTTPError as exc:
                problem = type(exc).__name__
            else:
                if response.is_success:
                    return
                problem, retry_after = _read_error(response)
                if response.status_code != 429 and response.status_code < 500:
                    raise TelegramError(problem)
                delay = delay if retry_after is None else retry_after
            if attempt == RETRIES or delay > MAX_WAIT_SECONDS:
                raise TelegramError(problem)
            await asyncio.sleep(delay)


@asynccontextmanager
async def open_telegram(settings: Settings) -> AsyncIterator[Telegram | None]:
    """Yields None when the bot is not set up."""
    token, chat_id = settings.telegram_bot_token, settings.telegram_chat_id
    if token is None or not chat_id:
        yield None
        return
    async with httpx.AsyncClient(timeout=20) as client:
        yield Telegram(token.get_secret_value(), chat_id, client)
