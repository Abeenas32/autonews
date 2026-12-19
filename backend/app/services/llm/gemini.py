"""Google Gemini provider (REST)."""

from typing import Any

import httpx

from app.services.llm.base import Completion, Prompt, TransientError
from app.services.llm.http import post_json

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"


class GeminiProvider:
    def __init__(self, *, model: str, api_key: str, client: httpx.AsyncClient) -> None:
        self.name = "gemini"
        self.model = model
        self._url = f"{GEMINI_BASE_URL}/models/{model}:generateContent"
        self._headers = {"x-goog-api-key": api_key}  # a header, so the key never lands in a URL log
        self._client = client

    async def generate(self, prompt: Prompt, schema: dict[str, Any]) -> Completion:
        body = {
            "systemInstruction": {"parts": [{"text": prompt.system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt.user}]}],
            "generationConfig": {
                "temperature": 0.2,
                "maxOutputTokens": 4096,
                "responseMimeType": "application/json",
                "responseJsonSchema": schema,
            },
        }
        data = await post_json(self._client, self._url, self._headers, body)
        try:
            # Empty when a safety filter blocked the answer; that then fails validation.
            candidates = data.get("candidates") or [{}]
            parts = (candidates[0].get("content") or {}).get("parts") or []
            text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
            usage = data.get("usageMetadata") or {}
        except (AttributeError, TypeError) as exc:
            raise TransientError("unexpected response shape") from exc
        return Completion(
            text=text,
            tokens_in=usage.get("promptTokenCount") or 0,
            tokens_out=(usage.get("candidatesTokenCount") or 0)
            + (usage.get("thoughtsTokenCount") or 0),
        )
