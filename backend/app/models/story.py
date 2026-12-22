"""Stories (articles about one event) and the user's ratings."""

from datetime import datetime
from typing import Any

from pgvector.sqlalchemy import HALFVEC
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.article import EMBEDDING_DIMENSIONS, Article
from app.models.base import Base


class Feedback(Base):
    """At most one rating per story."""

    __tablename__ = "feedback"
    __table_args__ = (CheckConstraint("rating IN (-1, 1)", name="ck_feedback_rating"),)

    story_id: Mapped[int] = mapped_column(
        ForeignKey("stories.id", ondelete="CASCADE"), primary_key=True
    )
    rating: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Story(Base):
    __tablename__ = "stories"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    summary: Mapped[str] = mapped_column(Text)
    # Publication times of the oldest and newest article.
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_updated: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    # Different sources, not articles: one site posting five updates is still one source.
    coverage_count: Mapped[int] = mapped_column(server_default="1")
    # coverage_count the title and summary were written for.
    summarized_coverage: Mapped[int] = mapped_column(server_default="1")
    centroid: Mapped[Any | None] = mapped_column(HALFVEC(EMBEDDING_DIMENSIONS), deferred=True)
    # The saga this event is part of, when stories on other days continue it.
    thread_id: Mapped[int | None] = mapped_column(
        ForeignKey("story_threads.id", ondelete="SET NULL"), index=True
    )

    articles: Mapped[list[Article]] = relationship(
        order_by=Article.published_at.desc(), viewonly=True
    )
    feedback: Mapped[Feedback | None] = relationship(viewonly=True)
