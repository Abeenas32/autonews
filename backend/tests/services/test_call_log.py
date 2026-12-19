from sqlalchemy import select

from app.core.db import SessionFactory
from app.models import LLMCall
from app.services.llm.call_log import CallRecord, DatabaseCallLog


async def test_call_log_writes_to_the_database(sessions: SessionFactory) -> None:
    record = CallRecord(purpose="p", provider="x", model="m", latency_ms=5, ok=False, error="e")
    await DatabaseCallLog(sessions).record(record)
    async with sessions() as session:
        [row] = (await session.scalars(select(LLMCall))).all()
    assert (row.ok, row.error, row.latency_ms) == (False, "e", 5)
