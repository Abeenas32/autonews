"""Chat endpoint: answers as server-sent events.

Events: `sources` (a list, sent first), `text` (parts of the answer), then `done` or `error`.
"""

import json
from collections.abc import AsyncIterator, Callable
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from app.api.deps import SettingsDep
from app.core.config import Settings
from app.core.db import get_session_factory
from app.schemas.chat import ChatRequest
from app.services.embeddings.base import EmbeddingUnavailableError
from app.services.embeddings.factory import open_embedder
from app.services.llm.call_log import DatabaseCallLog
from app.services.llm.factory import llm_router
from app.services.rag.answer import ErrorEvent, Event, SourcesEvent, TextEvent, answer
from app.services.rag.plan import Turn
from app.services.rag.rerank import get_reranker
from app.services.rag.search import Filters
from app.utils.rate_limit import WindowLimiter

router = APIRouter(prefix="/chat", tags=["chat"])

Answerer = Callable[[ChatRequest, Settings], AsyncIterator[Event]]


async def answer_request(body: ChatRequest, settings: Settings) -> AsyncIterator[Event]:
    sessions = get_session_factory()
    log = DatabaseCallLog(sessions)
    arguments: dict[str, Any] = {
        "reranker": get_reranker(),
        "settings": settings,
        "question": body.question,
        "history": [Turn(turn.role, turn.text) for turn in body.history],
        "chosen": Filters(days=body.days, category=body.category),
    }
    async with llm_router(settings, log) as llm:
        try:
            async with open_embedder(settings, log) as embedder:
                async for event in answer(sessions, llm, embedder, **arguments):
                    yield event
        except EmbeddingUnavailableError:  # no key: keyword search still works
            async for event in answer(sessions, llm, None, **arguments):
                yield event


def get_answerer() -> Answerer:
    return answer_request


_limiter = WindowLimiter(limit=10, seconds=60)


def get_limiter() -> WindowLimiter:
    return _limiter


def _sse(name: str, data: object) -> str:
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


async def _encode(events: AsyncIterator[Event]) -> AsyncIterator[str]:
    async for event in events:
        match event:
            case SourcesEvent(sources):
                yield _sse(
                    "sources",
                    [
                        {
                            "title": source.title,
                            "url": source.url,
                            "source": source.source,
                            "published_at": source.published_at.isoformat(),
                        }
                        for source in sources
                    ],
                )
            case TextEvent(text):
                yield _sse("text", text)
            case ErrorEvent(message):
                yield _sse("error", message)
                return
    yield _sse("done", None)


@router.post("", response_class=StreamingResponse)
async def chat(
    body: ChatRequest,
    settings: SettingsDep,
    answerer: Annotated[Answerer, Depends(get_answerer)],
    limiter: Annotated[WindowLimiter, Depends(get_limiter)],
) -> StreamingResponse:
    if not limiter.allow():
        raise HTTPException(429, "Too many questions. Wait a minute, then try again.")
    return StreamingResponse(
        _encode(answerer(body, settings)),
        media_type="text/event-stream",
        # Proxies must pass every part on at once.
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
