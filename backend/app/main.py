"""FastAPI application."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api import articles, categories, chat, sources, stories, watchlist
from app.api.deps import SessionDep, require_token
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


app = FastAPI(
    title="News Agent",
    version="0.1.0",
    lifespan=lifespan,
    # Also switches off /docs and /redoc.
    openapi_url="/openapi.json" if get_settings().environment == "development" else None,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origin_list,
    allow_methods=["*"],
    allow_headers=["*"],
)
for module in (articles, categories, chat, sources, stories, watchlist):
    app.include_router(module.router, dependencies=[Depends(require_token)])


@app.get("/health", tags=["health"])
async def health(session: SessionDep) -> dict[str, str]:
    try:
        await session.execute(text("SELECT 1"))
    except Exception as exc:
        logger.exception("Health check failed")
        raise HTTPException(503, "Database unavailable") from exc
    return {"status": "ok"}
