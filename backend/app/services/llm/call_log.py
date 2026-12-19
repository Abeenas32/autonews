"""Records every LLM attempt in the llm_calls table."""

import logging
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from sqlalchemy.exc import SQLAlchemyError

from app.core.db import SessionFactory
from app.models import LLMCall

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CallRecord:
    purpose: str
    provider: str
    model: str
    latency_ms: int
    ok: bool
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: Decimal = Decimal(0)
    error: str | None = None


class CallLog(Protocol):
    async def record(self, call: CallRecord) -> None: ...


class DatabaseCallLog:
    """Uses its own session so records survive a rollback of the caller's work."""

    def __init__(self, sessions: SessionFactory) -> None:
        self._sessions = sessions

    async def record(self, call: CallRecord) -> None:
        try:
            async with self._sessions() as session:
                session.add(LLMCall(**vars(call)))
                await session.commit()
        except SQLAlchemyError:
            logger.exception("Could not record LLM call")
