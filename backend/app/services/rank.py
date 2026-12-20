"""Scores stories for the user.

Computed while reading instead of in the pipeline, so recency is never stale and a rating
changes the feed at once.
"""

import math
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import ColumnElement, Float, case, cast, func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.selectable import ScalarSelect

from app.models import Article, Feedback, Source, Story
from app.services.embeddings.base import Vector

# Each part is roughly 0 to 1, so the weights are comparable.
W_INTEREST = 2.0
W_RECENCY = 1.0
W_COVERAGE = 0.6
W_SOURCE = 0.2

RECENCY_HALF_LIFE_HOURS = 12.0
FULL_COVERAGE = 8  # more sources than this add nothing
DISLIKE_SHARE = 0.5  # a dislike is a weaker signal than a like
DISLIKED_PENALTY = 2.0


def _normalized(vector: Vector) -> Vector | None:
    length = math.sqrt(math.fsum(value * value for value in vector))
    return [value / length for value in vector] if length else None


def interest_vector(liked: Vector | None, disliked: Vector | None) -> Vector | None:
    """Points towards liked stories and away from disliked ones. None without ratings."""
    if liked is None and disliked is None:
        return None
    size = len(liked or disliked or [])
    plus, minus = liked or [0.0] * size, disliked or [0.0] * size
    return _normalized([p - DISLIKE_SHARE * m for p, m in zip(plus, minus, strict=True)])


async def load_interest(session: AsyncSession) -> Vector | None:
    async def average(rating: int) -> Vector | None:
        value: Any = await session.scalar(
            select(func.avg(Story.centroid, type_=Story.centroid.type))
            .join(Feedback, Feedback.story_id == Story.id)
            .where(Feedback.rating == rating)
        )
        return None if value is None else list(value)

    return interest_vector(await average(1), await average(-1))


def _source_weight() -> ScalarSelect[Any]:
    return (
        select(func.avg(Source.weight))
        .join(Article, Article.source_id == Source.id)
        .where(Article.story_id == Story.id)
        .correlate(Story)
        .scalar_subquery()
    )


def score(interest: Vector | None, now: datetime | None = None) -> ColumnElement[float]:
    """SQL expression; the statement must outer join Feedback."""
    now = now or datetime.now(UTC)
    hours = func.extract("epoch", literal(now) - Story.last_updated) / 3600.0
    recency = func.exp(-math.log(2) / RECENCY_HALF_LIFE_HOURS * func.greatest(hours, 0))
    coverage = func.least(func.ln(Story.coverage_count) / math.log(FULL_COVERAGE), 1.0)
    total: ColumnElement[Any] = (
        W_RECENCY * cast(recency, Float)
        + W_COVERAGE * cast(coverage, Float)
        + W_SOURCE * func.coalesce(_source_weight(), 1.0)
        - case((Feedback.rating == -1, DISLIKED_PENALTY), else_=0.0)
    )
    if interest is not None:
        total += W_INTEREST * func.coalesce(1 - Story.centroid.cosine_distance(interest), 0.0)
    return total
