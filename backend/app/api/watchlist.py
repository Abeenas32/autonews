"""Watchlist endpoints."""

from fastapi import APIRouter, HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.api.deps import SessionDep
from app.models import WatchEntry
from app.schemas.watchlist import WatchEntryCreate, WatchEntryOut

router = APIRouter(prefix="/watchlist", tags=["watchlist"])


@router.get("", response_model=list[WatchEntryOut])
async def list_entries(session: SessionDep) -> object:
    return (await session.scalars(select(WatchEntry).order_by(func.lower(WatchEntry.term)))).all()


@router.post("", response_model=WatchEntryOut, status_code=201)
async def add_entry(body: WatchEntryCreate, session: SessionDep) -> object:
    entry = WatchEntry(**body.model_dump())
    session.add(entry)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(409, "You already watch this") from exc
    await session.refresh(entry)
    return entry


@router.delete("/{entry_id}", status_code=204)
async def delete_entry(entry_id: int, session: SessionDep) -> None:
    entry = await session.get(WatchEntry, entry_id)
    if entry is None:
        raise HTTPException(404, "Watchlist entry not found")
    await session.delete(entry)
    await session.commit()
