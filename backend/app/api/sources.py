"""Source endpoints."""

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.api.deps import SessionDep
from app.models import Category, Source
from app.schemas.sources import SourceOut, SourceUpdate

router = APIRouter(prefix="/sources", tags=["sources"])


@router.get("", response_model=list[SourceOut])
async def list_sources(session: SessionDep) -> object:
    return (await session.scalars(select(Source).order_by(Source.name))).all()


@router.patch("/{source_id}", response_model=SourceOut)
async def update_source(source_id: int, body: SourceUpdate, session: SessionDep) -> object:
    source = await session.get(Source, source_id)
    if source is None:
        raise HTTPException(404, "Source not found")
    changes = body.model_dump(exclude_unset=True)
    hint = changes.get("default_category_id")
    if hint is not None and await session.get(Category, hint) is None:
        raise HTTPException(422, "Category not found")
    for field, value in changes.items():
        setattr(source, field, value)
    await session.commit()
    return source
