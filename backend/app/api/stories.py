"""Story endpoints: the feed, the top stories and ratings."""

from datetime import UTC, datetime, timedelta
from typing import Annotated
from zoneinfo import available_timezones

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import ColumnElement, delete, select
from sqlalchemy.dialects.postgresql import insert

from app.api.deps import SessionDep, SettingsDep
from app.models import Article, Feedback, Story, StoryThread
from app.schemas.stories import FeedbackIn, StoryOut, StoryPage, ThreadOut
from app.services import stories as service

router = APIRouter(prefix="/stories", tags=["stories"])


def _has_articles() -> ColumnElement[bool]:
    return select(Article.id).where(Article.story_id == Story.id).exists()


async def _category_filter(session: SessionDep, slug: str) -> ColumnElement[bool]:
    category_id = await service.category_id_for(session, slug)
    if category_id is None:
        raise HTTPException(404, "Category not found")
    return service.in_category(category_id)


@router.get("", response_model=StoryPage)
async def list_stories(
    session: SessionDep,
    category: Annotated[str | None, Query(description="Category slug")] = None,
    q: Annotated[str | None, Query(max_length=200, description="Text to find")] = None,
    tz: Annotated[str, Query(max_length=64, description="Decides where a day starts")] = "UTC",
    days: Annotated[int | None, Query(ge=1, le=365, description="Updated this recently")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> object:
    """Newest day first; within a day, the stories that fit the user best."""
    if tz not in available_timezones():
        raise HTTPException(422, "Unknown time zone")
    filters = [_has_articles()]
    if category:
        filters.append(await _category_filter(session, category))
    if q and q.strip():
        filters.append(service.matches_text(q.strip()))
    if days is not None:
        filters.append(Story.last_updated >= datetime.now(UTC) - timedelta(days=days))
    stories, total = await service.list_by_day(
        session, filters, time_zone=tz, limit=limit, offset=offset
    )
    return StoryPage(items=[StoryOut.of(story) for story in stories], total=total)


@router.get("/top", response_model=list[StoryOut])
async def top(
    session: SessionDep,
    settings: SettingsDep,
    category: Annotated[str | None, Query(description="Category slug")] = None,
    limit: Annotated[int, Query(ge=1, le=20)] = 5,
) -> object:
    filters = [_has_articles()]
    if category:
        filters.append(await _category_filter(session, category))
    stories = await service.top_stories(
        session, hours=settings.top_stories_hours, limit=limit, filters=filters
    )
    return [StoryOut.of(story) for story in stories]


@router.get("/{story_id}", response_model=StoryOut)
async def get_story(story_id: int, session: SessionDep) -> object:
    story = await session.scalar(
        service.with_details(select(Story)).where(Story.id == story_id, _has_articles())
    )
    if story is None:
        raise HTTPException(404, "Story not found")
    return StoryOut.of(story)


@router.get("/{story_id}/timeline", response_model=ThreadOut)
async def get_timeline(story_id: int, session: SessionDep) -> object:
    """The saga this story is part of, oldest chapter first."""
    thread_id = await session.scalar(select(Story.thread_id).where(Story.id == story_id))
    thread = await session.get(StoryThread, thread_id) if thread_id is not None else None
    if thread is None:
        raise HTTPException(404, "This story has no timeline")
    stories = await session.scalars(
        select(Story)
        .where(Story.thread_id == thread.id, _has_articles())
        .order_by(Story.first_seen, Story.id)
    )
    return ThreadOut.of(thread, stories.all())


@router.put("/{story_id}/feedback", status_code=204)
async def rate(story_id: int, body: FeedbackIn, session: SessionDep) -> None:
    if await session.get(Story, story_id) is None:
        raise HTTPException(404, "Story not found")
    await session.execute(
        insert(Feedback)
        .values(story_id=story_id, rating=body.rating)
        .on_conflict_do_update(index_elements=[Feedback.story_id], set_={"rating": body.rating})
    )
    await session.commit()


@router.delete("/{story_id}/feedback", status_code=204)
async def clear_rating(story_id: int, session: SessionDep) -> None:
    await session.execute(delete(Feedback).where(Feedback.story_id == story_id))
    await session.commit()
