"""LLM provider interface and errors."""

import json
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict


class LLMSchema(BaseModel):
    """Base for structured outputs.

    Strict JSON modes need every field required and no extras, and several reject
    keywords such as maxLength, so put value limits in validators, not in Field().
    """

    model_config = ConfigDict(extra="forbid")


@dataclass(frozen=True)
class Prompt:
    system: str
    user: str


@dataclass(frozen=True)
class Completion:
    text: str
    tokens_in: int = 0
    tokens_out: int = 0


@dataclass(frozen=True)
class StreamPart:
    """A piece of a streamed answer. Token counts arrive once, usually at the end."""

    text: str = ""
    tokens_in: int = 0
    tokens_out: int = 0


class ProviderError(Exception):
    """The provider rejected the request; retrying it unchanged will not help."""


class TransientError(ProviderError):
    """Rate limit, timeout or server error."""

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class AuthError(ProviderError):
    """Missing, invalid or unauthorized key."""


class LLMUnavailableError(Exception):
    """No provider could answer. Says nothing about the input."""


class LLMOutputError(Exception):
    """Providers answered, but never with valid output for this input."""


class LLMProvider(Protocol):
    @property
    def name(self) -> str: ...
    @property
    def model(self) -> str: ...
    async def generate(self, prompt: Prompt, schema: dict[str, Any]) -> Completion: ...
    def stream(self, prompt: Prompt) -> AsyncIterator[StreamPart]: ...


def extract_json(text: str) -> str:
    """Drop reasoning and markdown fences that some models wrap around the JSON."""
    if "</think>" in text:
        text = text.rsplit("</think>", 1)[1]
    start, end = text.find("{"), text.rfind("}")
    return text[start : end + 1] if 0 <= start < end else text


def with_schema_instructions(prompt: Prompt, schema: dict[str, Any]) -> Prompt:
    """For models without native structured output: describe the schema in the prompt."""
    return Prompt(
        system=f"{prompt.system}\n\nReply with one JSON object only, matching this JSON Schema:\n"
        f"{json.dumps(schema, ensure_ascii=False)}",
        user=prompt.user,
    )
