"""Embedding provider interface, and the wrapper the rest of the app uses."""

import asyncio
import logging
import math
import time
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from app.models.article import EMBEDDING_DIMENSIONS
from app.services.llm.base import ProviderError, TransientError
from app.services.llm.call_log import CallLog, CallRecord
from app.utils.rate_limit import RateLimiter

logger = logging.getLogger(__name__)

RETRIES = 2

Vector = list[float]


class TextKind(StrEnum):
    """Search models embed a question differently from the text that answers it."""

    DOCUMENT = "document"
    QUERY = "query"


# The pipeline can sit out a one-minute quota; someone waiting for a chat answer cannot.
MAX_BACKOFF_SECONDS = {TextKind.DOCUMENT: 65.0, TextKind.QUERY: 10.0}


class EmbeddingUnavailableError(Exception):
    """No vectors: missing key, quota used up, or the provider is down."""


@dataclass(frozen=True)
class EmbeddingResult:
    vectors: list[Vector]
    tokens: int = 0


class EmbeddingProvider(Protocol):
    @property
    def name(self) -> str: ...
    @property
    def model(self) -> str: ...
    async def embed(self, texts: Sequence[str], kind: TextKind) -> EmbeddingResult: ...


def fit(vector: Sequence[float]) -> Vector:
    """Shorten to the stored size and scale to length 1.

    The supported models are trained so that the first values work on their own.
    """
    if len(vector) < EMBEDDING_DIMENSIONS:
        raise ProviderError(
            f"model returned {len(vector)} dimensions, need at least {EMBEDDING_DIMENSIONS}"
        )
    head = vector[:EMBEDDING_DIMENSIONS]
    length = math.sqrt(math.fsum(value * value for value in head))
    if not length:
        raise ProviderError("model returned an all-zero vector")
    return [value / length for value in head]


class Embedder:
    """Adds batching, rate limiting, retries and logging to a provider."""

    def __init__(
        self,
        provider: EmbeddingProvider,
        limiter: RateLimiter,
        call_log: CallLog,
        batch_size: int = 32,
        backoff_seconds: float = 1.0,
        *,
        limit_texts: bool = False,
    ) -> None:
        """`limit_texts`: the provider's rate limit counts texts, not requests."""
        self._provider = provider
        self._limiter = limiter
        self._log = call_log
        self._backoff = backoff_seconds
        self._limit_texts = limit_texts
        self.batch_size = batch_size

    @property
    def model(self) -> str:
        return self._provider.model

    async def documents(self, texts: Sequence[str]) -> list[Vector]:
        vectors: list[Vector] = []
        for start in range(0, len(texts), self.batch_size):
            batch = texts[start : start + self.batch_size]
            vectors += await self._embed(batch, TextKind.DOCUMENT)
        return vectors

    async def query(self, text: str) -> Vector:
        return (await self._embed([text], TextKind.QUERY))[0]

    async def _embed(self, texts: Sequence[str], kind: TextKind) -> list[Vector]:
        for attempt in range(RETRIES + 1):
            await self._limiter.wait(len(texts) if self._limit_texts else 1)
            started = time.monotonic()
            try:
                result = await self._provider.embed(texts, kind)
                if len(result.vectors) != len(texts):
                    raise ProviderError(f"{len(result.vectors)} vectors for {len(texts)} texts")
                vectors = [fit(vector) for vector in result.vectors]
            except ProviderError as exc:
                await self._record(kind, started, error=str(exc))
                delay = getattr(exc, "retry_after", None) or self._backoff * 2**attempt
                if (
                    not isinstance(exc, TransientError)
                    or attempt == RETRIES
                    or delay > MAX_BACKOFF_SECONDS[kind]
                ):
                    raise EmbeddingUnavailableError(f"{self._provider.name}: {exc}") from exc
                await asyncio.sleep(delay)
            else:
                await self._record(kind, started, tokens=result.tokens)
                return vectors
        raise AssertionError("unreachable")

    async def _record(
        self, kind: TextKind, started: float, tokens: int = 0, error: str | None = None
    ) -> None:
        await self._log.record(
            CallRecord(
                purpose=f"embed_{kind}",
                provider=self._provider.name,
                model=self._provider.model,
                latency_ms=round((time.monotonic() - started) * 1000),
                ok=error is None,
                tokens_in=tokens,
                error=error[:500] if error else None,
            )
        )
