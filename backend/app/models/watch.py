"""Watchlist entries, alerts about them, and sent digests."""

from datetime import date, datetime
from typing import Any

from pgvector.sqlalchemy import HALFVEC
from sqlalchemy import DateTime, ForeignKey, Index, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.article import EMBEDDING_DIMENSIONS
from app.models.base import Base


class WatchEntry(Base):
    __tablename__ = "watchlist"
    __table_args__ = (Index("uq_watchlist_term_lower", func.lower(text("term")), unique=True),)

    id: Mapped[int] = mapped_column(primary_key=True)
    term: Mapped[str] = mapped_column(String(80))
    kind: Mapped[str] = mapped_column(String(20))  # person, team, company or topic
    # Topics only; filled by the pipeline.
    embedding: Mapped[Any | None] = mapped_column(HALFVEC(EMBEDDING_DIMENSIONS), deferred=True)
    embedding_model: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Alert(Base):
    """The verdict on one story for one entry. Kept even when nothing is sent."""

    __tablename__ = "alerts"

    watchlist_id: Mapped[int] = mapped_column(
        ForeignKey("watchlist.id", ondelete="CASCADE"), primary_key=True
    )
    story_id: Mapped[int] = mapped_column(
        ForeignKey("stories.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    importance: Mapped[int]  # 1 to 5; 0 means the story is not about the entry
    reason: Mapped[str] = mapped_column(Text, server_default="")
    notify: Mapped[bool]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Digest(Base):
    """One row per day, so a repeated job does not send the digest twice."""

    __tablename__ = "digests"

    day: Mapped[date] = mapped_column(primary_key=True)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
