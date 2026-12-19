"""Builds the router from settings."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx

from app.core.config import Settings
from app.services.llm.base import LLMProvider
from app.services.llm.call_log import CallLog
from app.services.llm.gemini import GeminiProvider
from app.services.llm.openai_compatible import (
    GROQ_BASE_URL,
    NVIDIA_BASE_URL,
    OpenAICompatibleProvider,
)
from app.services.llm.router import LLMRouter, ProviderSlot
from app.utils.rate_limit import RateLimiter


def _build_slot(name: str, settings: Settings, client: httpx.AsyncClient) -> ProviderSlot | None:
    """Return None when the provider has no API key."""
    provider: LLMProvider
    if name == "nvidia":
        if settings.nvidia_api_key is None:
            return None
        rpm = settings.nvidia_requests_per_minute
        provider = OpenAICompatibleProvider(
            name=name,
            model=settings.nvidia_model,
            base_url=NVIDIA_BASE_URL,
            api_key=settings.nvidia_api_key.get_secret_value(),
            client=client,
            extra_body=settings.nvidia_extra_body,
        )
    elif name == "groq":
        if settings.groq_api_key is None:
            return None
        rpm = settings.groq_requests_per_minute
        provider = OpenAICompatibleProvider(
            name=name,
            model=settings.groq_model,
            base_url=GROQ_BASE_URL,
            api_key=settings.groq_api_key.get_secret_value(),
            client=client,
        )
    elif name == "gemini":
        if settings.gemini_api_key is None:
            return None
        rpm = settings.gemini_requests_per_minute
        provider = GeminiProvider(
            model=settings.gemini_model,
            api_key=settings.gemini_api_key.get_secret_value(),
            client=client,
        )
    else:
        raise ValueError(f"unknown LLM provider in LLM_PROVIDERS: {name!r}")
    price = settings.llm_prices.get(provider.model, (0.0, 0.0))
    return ProviderSlot(provider=provider, limiter=RateLimiter(60 / rpm), price=price)


@asynccontextmanager
async def llm_router(settings: Settings, call_log: CallLog) -> AsyncIterator[LLMRouter]:
    async with httpx.AsyncClient(timeout=settings.llm_timeout_seconds) as client:
        slots = [_build_slot(name, settings, client) for name in settings.provider_order]
        yield LLMRouter([slot for slot in slots if slot is not None], call_log)
