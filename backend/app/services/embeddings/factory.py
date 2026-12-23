"""Builds the embedder from settings."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx

from app.core.config import Settings
from app.services.embeddings.base import Embedder, EmbeddingProvider, EmbeddingUnavailableError
from app.services.embeddings.gemini import GeminiEmbeddings
from app.services.embeddings.local import LocalEmbeddings
from app.services.embeddings.nvidia import NvidiaEmbeddings
from app.services.llm.call_log import CallLog
from app.utils.rate_limit import RateLimiter


def _build(settings: Settings, client: httpx.AsyncClient) -> EmbeddingProvider:
    name = settings.embedding_provider
    if name == "local":
        return LocalEmbeddings(model=settings.local_embedding_model)
    key = settings.nvidia_api_key if name == "nvidia" else settings.gemini_api_key
    if key is None:
        raise EmbeddingUnavailableError(f"{name.upper()}_API_KEY is not set")
    if name == "nvidia":
        return NvidiaEmbeddings(
            model=settings.nvidia_embedding_model, api_key=key.get_secret_value(), client=client
        )
    return GeminiEmbeddings(
        model=settings.gemini_embedding_model, api_key=key.get_secret_value(), client=client
    )


def _limiter(settings: Settings) -> RateLimiter:
    if settings.embedding_provider == "local":
        return RateLimiter(0)
    if settings.embedding_provider == "gemini":
        return RateLimiter(60 / settings.gemini_embedding_texts_per_minute)
    return RateLimiter(60 / settings.embedding_requests_per_minute)


@asynccontextmanager
async def open_embedder(settings: Settings, call_log: CallLog) -> AsyncIterator[Embedder]:
    """Raises EmbeddingUnavailableError when the chosen provider has no key."""
    async with httpx.AsyncClient(timeout=settings.llm_timeout_seconds) as client:
        yield Embedder(
            _build(settings, client),
            _limiter(settings),
            call_log,
            batch_size=settings.embedding_batch_size,
            limit_texts=settings.embedding_provider == "gemini",
        )
