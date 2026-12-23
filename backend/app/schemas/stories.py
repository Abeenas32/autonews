"""Story request and response models."""

from collections.abc import Sequence
from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel

from app.models import Story, StoryThread
from app.schemas.categories import CategoryBrief
from app.services.stories import lead_article, story_categories


class StoryArticle(BaseModel):
    id: int
    url: str
    headline: str
    source: str
    published_at: datetime


class StoryOut(BaseModel):
    id: int
    headline: str
    intro: str
    url: str
    first_seen: datetime
    last_updated: datetime
    coverage_count: int
    thread_id: int | None
    rating: Literal[-1, 1] | None
    categories: list[CategoryBrief]
    articles: list[StoryArticle]

    @classmethod
    def of(cls, story: Story) -> Self:
        return cls.model_validate(
            {
                "id": story.id,
                "headline": story.title,
                "intro": story.summary,
                "url": lead_article(story).url,
                "first_seen": story.first_seen,
                "last_updated": story.last_updated,
                "coverage_count": story.coverage_count,
                "thread_id": story.thread_id,
                "rating": story.feedback.rating if story.feedback else None,
                "categories": [CategoryBrief.model_validate(c) for c in story_categories(story)],
                "articles": [
                    {
                        "id": article.id,
                        "url": article.url,
                        "headline": article.headline,
                        "source": article.source.name,
                        "published_at": article.published_at,
                    }
                    for article in story.articles
                ],
            }
        )


class StoryPage(BaseModel):
    items: list[StoryOut]
    total: int


class FeedbackIn(BaseModel):
    rating: Literal[-1, 1]


class TimelineEntryOut(BaseModel):
    story_id: int
    date: datetime
    headline: str
    text: str
    coverage_count: int


class ThreadOut(BaseModel):
    id: int
    title: str
    entries: list[TimelineEntryOut]

    @classmethod
    def of(cls, thread: StoryThread, stories: Sequence[Story]) -> Self:
        """Every story of the thread, oldest first. Stories the timeline was not yet
        written for show their summary instead of a timeline sentence."""
        written = {entry["story_id"]: entry["text"] for entry in thread.timeline}
        return cls(
            id=thread.id,
            title=thread.title,
            entries=[
                TimelineEntryOut(
                    story_id=story.id,
                    date=story.first_seen,
                    headline=story.title,
                    text=written.get(story.id, story.summary),
                    coverage_count=story.coverage_count,
                )
                for story in stories
            ],
        )
