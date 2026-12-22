"""Threads: stories on different days that belong to one developing saga."""

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class StoryThread(Base):
    __tablename__ = "story_threads"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    # [{"story_id": int, "text": str}], oldest first. Dates come from the stories.
    timeline: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default="[]")
    # Number of stories the timeline was written for.
    timeline_story_count: Mapped[int] = mapped_column(server_default="0")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
