"""Provider for OpenAI-compatible chat APIs: NVIDIA and Groq."""

from collections.abc import AsyncIterator
from typing import Any

import httpx

from app.services.llm.base import (
    AuthError,
    Completion,
    Prompt,
    ProviderError,
    StreamPart,
    TransientError,
    with_schema_instructions,
)
from app.services.llm.http import post_json, stream_json

NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"
GROQ_BASE_URL = "https://api.groq.com/openai/v1"


class OpenAICompatibleProvider:
    def __init__(
        self,
        *,
        name: str,
        model: str,
        base_url: str,
        api_key: str,
        client: httpx.AsyncClient,
        extra_body: dict[str, Any] | None = None,
    ) -> None:
        self.name = name
        self.model = model
        self._url = f"{base_url}/chat/completions"
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self._client = client
        self._extra_body = extra_body or {}
        self._native_schema = True

    async def generate(self, prompt: Prompt, schema: dict[str, Any]) -> Completion:
        if self._native_schema:
            response_format = {
                "type": "json_schema",
                "json_schema": {"name": "output", "strict": True, "schema": schema},
            }
            try:
                return await self._chat(
                    prompt, {**self._extra_body, "response_format": response_format}
                )
            except (TransientError, AuthError):
                raise
            except ProviderError:
                # Possibly no structured output on this model. Ask in the prompt instead.
                completion = await self._chat(with_schema_instructions(prompt, schema), {})
                self._native_schema = False
                return completion
        return await self._chat(with_schema_instructions(prompt, schema), {})

    async def stream(self, prompt: Prompt) -> AsyncIterator[StreamPart]:
        extra = {**self._extra_body, "stream": True, "stream_options": {"include_usage": True}}
        async for data in stream_json(
            self._client, self._url, self._headers, self._body(prompt, extra)
        ):
            try:
                choices = data.get("choices") or [{}]  # the last event only has the usage
                text = (choices[0].get("delta") or {}).get("content") or ""
                usage = data.get("usage") or {}
            except (AttributeError, IndexError, TypeError) as exc:
                raise TransientError("unexpected stream event") from exc
            yield StreamPart(
                text, usage.get("prompt_tokens") or 0, usage.get("completion_tokens") or 0
            )

    def _body(self, prompt: Prompt, extra: dict[str, Any]) -> dict[str, Any]:
        return {
            "model": self.model,
            "messages": [
                {"role": "system", "content": prompt.system},
                {"role": "user", "content": prompt.user},
            ],
            "temperature": 0.2,
            "max_tokens": 4096,
            **extra,
        }

    async def _chat(self, prompt: Prompt, extra: dict[str, Any]) -> Completion:
        body = self._body(prompt, extra)
        data = await post_json(self._client, self._url, self._headers, body)
        try:
            text = data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as exc:
            raise TransientError("response has no message") from exc
        usage = data.get("usage") or {}
        return Completion(
            text=text,
            tokens_in=usage.get("prompt_tokens") or 0,
            tokens_out=usage.get("completion_tokens") or 0,
        )
