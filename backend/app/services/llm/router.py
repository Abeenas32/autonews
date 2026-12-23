"""Tries providers in order, with retries, validation and logging."""

import asyncio
import logging
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from decimal import Decimal
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from app.services.llm.base import (
    AuthError,
    Completion,
    LLMOutputError,
    LLMProvider,
    LLMUnavailableError,
    Prompt,
    ProviderError,
    TransientError,
    extract_json,
)
from app.services.llm.call_log import CallLog, CallRecord
from app.utils.rate_limit import RateLimiter

T = TypeVar("T", bound=BaseModel)

logger = logging.getLogger(__name__)

TRANSIENT_RETRIES = 2
OUTPUT_RETRIES = 1
MAX_BACKOFF_SECONDS = 30.0
# Give up on a provider for this run after this many calls in a row used up their retries.
MAX_CONSECUTIVE_FAILURES = 3


@dataclass
class ProviderSlot:
    provider: LLMProvider
    limiter: RateLimiter
    price: tuple[float, float] = (0.0, 0.0)  # USD per 1M tokens: input, output
    failures: int = 0
    disabled: bool = False


class _OutputInvalidError(Exception):
    """Internal: this provider's answer failed validation even after a retry."""


class LLMRouter:
    """Create one per run: disabled providers stay disabled for the router's lifetime."""

    def __init__(
        self, slots: list[ProviderSlot], call_log: CallLog, backoff_seconds: float = 1.0
    ) -> None:
        self._slots = slots
        self._log = call_log
        self._backoff = backoff_seconds

    @property
    def available(self) -> bool:
        return any(not slot.disabled for slot in self._slots)

    async def complete(self, prompt: Prompt, schema: type[T], purpose: str) -> T:
        output_error: str | None = None
        for slot in self._slots:
            if slot.disabled:
                continue
            try:
                result = await self._ask(slot, prompt, schema, purpose)
            except _OutputInvalidError as exc:
                slot.failures = 0
                output_error = f"{slot.provider.name}: {exc}"
            except AuthError as exc:
                slot.disabled = True
                logger.error("%s rejected the API key, skipping it: %s", slot.provider.name, exc)
            except ProviderError as exc:
                slot.failures += 1
                slot.disabled = slot.failures >= MAX_CONSECUTIVE_FAILURES
                logger.warning(
                    "%s failed%s: %s",
                    slot.provider.name,
                    ", skipping it from now on" if slot.disabled else "",
                    exc,
                )
            else:
                slot.failures = 0
                return result
        if output_error is not None:
            raise LLMOutputError(output_error)
        raise LLMUnavailableError("no LLM provider is available")

    async def stream(self, prompt: Prompt, purpose: str) -> AsyncIterator[str]:
        """Plain text as it is written, for chat only; everything else uses `complete`.

        The provider can only change before the first text: the reader has already seen
        what was sent, and another model would start a different answer.
        """
        for slot in self._slots:
            if slot.disabled:
                continue
            await slot.limiter.wait()
            started = time.monotonic()
            text, tokens_in, tokens_out = "", 0, 0
            error: str | None = "stopped by the reader"  # unless the loop below ends normally
            try:
                async for part in slot.provider.stream(prompt):
                    # Running totals, not increments: some providers repeat them.
                    tokens_in = max(tokens_in, part.tokens_in)
                    tokens_out = max(tokens_out, part.tokens_out)
                    if part.text:
                        text += part.text
                        yield part.text
                error = None if text else "empty answer"
            except ProviderError as exc:
                error = str(exc)
                slot.disabled = slot.disabled or isinstance(exc, AuthError)
                logger.warning("%s failed while streaming: %s", slot.provider.name, exc)
            finally:
                await self._record(
                    slot, purpose, started, Completion(text, tokens_in, tokens_out), error
                )
            if error is None:
                return
            if text:
                raise LLMUnavailableError(f"{slot.provider.name} stopped in the middle")
        raise LLMUnavailableError("no LLM provider is available")

    async def _ask(self, slot: ProviderSlot, prompt: Prompt, schema: type[T], purpose: str) -> T:
        current = prompt
        for attempt in range(OUTPUT_RETRIES + 1):
            completion, started = await self._generate(slot, current, schema, purpose)
            try:
                result = schema.model_validate_json(extract_json(completion.text))
            except ValidationError as exc:
                problem = _describe(exc)
                await self._record(slot, purpose, started, completion, f"invalid output: {problem}")
                if attempt == OUTPUT_RETRIES:
                    raise _OutputInvalidError(problem) from exc
                current = Prompt(
                    system=f"{prompt.system}\n\nA previous reply was rejected: {problem}. "
                    "Return corrected JSON.",
                    user=prompt.user,
                )
            else:
                await self._record(slot, purpose, started, completion)
                return result
        raise AssertionError("unreachable")

    async def _generate(
        self, slot: ProviderSlot, prompt: Prompt, schema: type[BaseModel], purpose: str
    ) -> tuple[Completion, float]:
        """Call the provider, retrying transient errors. Also returns the call's start time."""
        json_schema = schema.model_json_schema()
        for attempt in range(TRANSIENT_RETRIES + 1):
            await slot.limiter.wait()
            started = time.monotonic()
            try:
                return await slot.provider.generate(prompt, json_schema), started
            except ProviderError as exc:
                await self._record(slot, purpose, started, error=str(exc))
                if not isinstance(exc, TransientError) or attempt == TRANSIENT_RETRIES:
                    raise
                delay = exc.retry_after
                if delay is None:
                    delay = self._backoff * 2**attempt
                if delay > MAX_BACKOFF_SECONDS:
                    raise  # e.g. daily quota used up: move on rather than wait
                await asyncio.sleep(delay)
        raise AssertionError("unreachable")

    async def _record(
        self,
        slot: ProviderSlot,
        purpose: str,
        started: float,
        completion: Completion | None = None,
        error: str | None = None,
    ) -> None:
        tokens_in = completion.tokens_in if completion else 0
        tokens_out = completion.tokens_out if completion else 0
        cost = (tokens_in * slot.price[0] + tokens_out * slot.price[1]) / 1_000_000
        await self._log.record(
            CallRecord(
                purpose=purpose,
                provider=slot.provider.name,
                model=slot.provider.model,
                latency_ms=round((time.monotonic() - started) * 1000),
                ok=error is None,
                tokens_in=tokens_in,
                tokens_out=tokens_out,
                cost_usd=Decimal(str(round(cost, 6))),
                error=error[:500] if error else None,
            )
        )


def _describe(exc: ValidationError) -> str:
    """Summarize locations and messages only; never echo the model's output back."""
    return "; ".join(
        f"{'.'.join(str(part) for part in error['loc']) or 'root'}: {error['msg']}"
        for error in exc.errors()[:3]
    )
