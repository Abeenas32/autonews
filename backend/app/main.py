"""FastAPI application."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api import articles, categories, sources
from app.api.deps import SessionDep
from app.core.config import get_settings
from app.core.db import get_engine
from app.core.logging import setup_logging
from app.services.resort import get_resort_runner

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    setup_logging()
    yield
    await get_resort_runner().stop()
    await get_engine().dispose()


app = FastAPI(title="News Agent", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origin_list,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(articles.router)
app.include_router(categories.router)
app.include_router(sources.router)


@app.get("/health", tags=["health"])
async def health(session: SessionDep) -> dict[str, str]:
    try:
        await session.execute(text("SELECT 1"))
    except Exception as exc:
        logger.exception("Health check failed")
        raise HTTPException(503, "Database unavailable") from exc
    return {"status": "ok"}
