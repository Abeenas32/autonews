"""Links stories on different days into threads and writes their timelines.

Clustering asks "same event within 48 hours?"; threads ask "next chapter of the same
saga within two weeks?". That needs a lower similarity bar, so shared tags (people,
teams, companies) back it up.
"""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from pydantic import field_validator
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.db import SessionFactory
from app.models import Article, Story, StoryThread
from app.services.llm.base import LLMOutputError, LLMSchema
from app.services.llm.prompts import render
from app.services.llm.router import LLMRouter

logger = logging.getLogger(__name__)

CANDIDATES = 3  # nearest earlier stories to try
MIN_SHARED_TAGS = 2  # one shared tag is often just the topic ("nfl", "cricket")
TAG_MARGIN = 0.1  # extra similarity that links stories with fewer shared tags
MAX_TIMELINE_STORIES = 12  # newest stories sent to the LLM


@dataclass
class ThreadStats:
    linked: int = 0
    new_threads: int = 0


class TimelineEntry(LLMSchema):
    story_id: int
    text: str

    @field_validator("text")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("must not be empty")
        if len(value.split()) > 50:  # some slack over the 30 the prompt asks for
            raise ValueError("must be at most 30 words")
        return value


class TimelineOutput(LLMSchema):
    title: str
    entries: list[TimelineEntry]

    @field_validator("title")
    @classmethod
    def _title(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("must not be empty")
        return value


def same_thread(similarity: float, *, shared_tags: int, threshold: float) -> bool:
    """Whether a story continues an earlier one.

    `similarity` is the cosine similarity of the two story centroids, `shared_tags`
    the number of tags their articles have in common, `threshold` the provider's
    `thread_similarity`.
    """
    if similarity < threshold:
        return False
    # Shared names tell a saga from a topic: two NFL games read alike and share "nfl",
    # a saga shares its people and places too. Older articles have no tags, so a much
    # closer match is enough on its own.
    return shared_tags >= MIN_SHARED_TAGS or similarity >= threshold + TAG_MARGIN


async def story_tags(session: AsyncSession, story_id: int) -> set[str]:
    rows = await session.scalars(
        select(func.unnest(Article.tags)).where(Article.story_id == story_id).distinct()
    )
    return {normalize_tag(tag) for tag in rows}


def normalize_tag(tag: str) -> str:
    """'Travis-Head' and 'travis head' are the same name."""
    return " ".join(tag.replace("-", " ").replace("_", " ").lower().split())


async def _link(session: AsyncSession, story_id: int, settings: Settings) -> bool | None:
    """Thread one story. Returns None without a match, True when a thread was created."""
    story = (
        await session.execute(select(Story.first_seen, Story.centroid).where(Story.id == story_id))
    ).one()
    distance = Story.centroid.cosine_distance(story.centroid)
    candidates = (
        await session.execute(
            select(Story.id, Story.thread_id, (1 - distance).label("similarity"))
            .where(
                Story.id != story_id,
                Story.centroid.is_not(None),
                Story.first_seen
                <= story.first_seen - timedelta(hours=settings.thread_min_gap_hours),
                Story.first_seen >= story.first_seen - timedelta(days=settings.thread_window_days),
            )
            .order_by(distance)
            .limit(CANDIDATES)
        )
    ).all()
    if not candidates:
        return None

    tags = await story_tags(session, story_id)
    for candidate in candidates:
        shared = len(tags & await story_tags(session, candidate.id))
        if not same_thread(
            candidate.similarity, shared_tags=shared, threshold=settings.thread_threshold
        ):
            continue
        created = candidate.thread_id is None
        thread_id = candidate.thread_id
        if thread_id is None:
            title = await session.scalar(select(Story.title).where(Story.id == candidate.id))
            thread = StoryThread(title=title or "")
            session.add(thread)
            await session.flush()
            thread_id = thread.id
        await session.execute(
            update(Story).where(Story.id.in_([story_id, candidate.id])).values(thread_id=thread_id)
        )
        return created
    return None


async def link_pending(sessions: SessionFactory, settings: Settings) -> ThreadStats:
    """Oldest first, so a saga grows in order. Only looks back; later stories look at this one."""
    stats = ThreadStats()
    since = datetime.now(UTC) - timedelta(days=settings.thread_window_days)
    async with sessions() as session:
        pending = list(
            await session.scalars(
                select(Story.id)
                .where(
                    Story.thread_id.is_(None),
                    Story.centroid.is_not(None),
                    Story.first_seen >= since,
                )
                .order_by(Story.first_seen, Story.id)
            )
        )
        for story_id in pending:
            # An earlier story of this run may have pulled this one into a thread already.
            if await session.scalar(select(Story.thread_id).where(Story.id == story_id)):
                continue
            created = await _link(session, story_id, settings)
            if created is not None:
                stats.linked += 1
                stats.new_threads += created
            await session.commit()
    return stats


def _describe(stories: list[Story]) -> str:
    return "\n\n".join(
        f"Story {story.id} ({story.first_seen:%Y-%m-%d})\n{story.title}\n{story.summary}"
        for story in stories
    )


def clean_entries(output: TimelineOutput, story_ids: set[int]) -> list[dict[str, object]]:
    """Keep one entry per real story: the model may invent or repeat ids."""
    seen: set[int] = set()
    entries: list[dict[str, object]] = []
    for entry in output.entries:
        if entry.story_id in story_ids and entry.story_id not in seen:
            seen.add(entry.story_id)
            entries.append({"story_id": entry.story_id, "text": entry.text})
    return entries


async def write_timelines(sessions: SessionFactory, router: LLMRouter) -> int:
    """Rewrite threads that gained a story. Returns the number of rewritten timelines."""
    count = func.count(Story.id)
    async with sessions() as session:
        pending = (
            await session.execute(
                select(StoryThread.id, count.label("stories"))
                .join(Story, Story.thread_id == StoryThread.id)
                .group_by(StoryThread.id)
                .having(count > StoryThread.timeline_story_count)
                .order_by(func.max(Story.last_updated).desc())
            )
        ).all()

    written = 0
    for thread_id, story_count in pending:
        async with sessions() as session:
            stories = list(
                await session.scalars(
                    select(Story)
                    .where(Story.thread_id == thread_id)
                    .order_by(Story.first_seen.desc())
                    .limit(MAX_TIMELINE_STORIES)
                )
            )
        stories.reverse()  # oldest first, as the timeline reads
        values: dict[str, object] = {"timeline_story_count": story_count}
        try:
            output = await router.complete(
                render("timeline_v1", stories=_describe(stories)), TimelineOutput, "timeline"
            )
        except LLMOutputError as exc:
            # Keep the old text; the API shows story headlines where entries are missing.
            logger.warning("Thread %s timeline not written: %s", thread_id, exc)
        else:
            entries = clean_entries(output, {story.id for story in stories})
            if entries:
                values |= {"title": output.title, "timeline": entries}
                written += 1
            else:
                logger.warning("Thread %s timeline named no known story", thread_id)
        async with sessions() as session:
            await session.execute(
                update(StoryThread).where(StoryThread.id == thread_id).values(**values)
            )
            await session.commit()
    return written
