"""Reads stories for the feed, the digest and broad chat questions."""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from sqlalchemy import ColumnElement, Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer, selectinload

from app.models import Article, ArticleCategory, Category, Feedback, Story
from app.services.rank import load_interest, score


def in_category(category_id: int) -> ColumnElement[bool]:
    return Story.id.in_(
        select(Article.story_id)
        .join(ArticleCategory, ArticleCategory.article_id == Article.id)
        .where(ArticleCategory.category_id == category_id, Article.story_id.is_not(None))
    )


def matches_text(term: str) -> ColumnElement[bool]:
    """In the story itself or in any of its articles."""
    in_articles = select(Article.story_id).where(
        Article.story_id.is_not(None),
        or_(
            *(
                column.icontains(term, autoescape=True)
                for column in (Article.headline, Article.intro, Article.title)
            )
        ),
    )
    return or_(
        Story.title.icontains(term, autoescape=True),
        Story.summary.icontains(term, autoescape=True),
        Story.id.in_(in_articles),
    )


def with_details(query: Select[Story]) -> Select[Story]:
    articles = selectinload(Story.articles)
    return query.options(
        articles.options(
            defer(Article.raw_text),
            selectinload(Article.source),
            selectinload(Article.categories),
        ),
        selectinload(Story.feedback),
    )


async def category_id_for(session: AsyncSession, slug: str) -> int | None:
    return await session.scalar(select(Category.id).where(Category.slug == slug))


async def list_by_day(
    session: AsyncSession,
    filters: Sequence[ColumnElement[bool]],
    *,
    time_zone: str,
    limit: int,
    offset: int,
) -> tuple[Sequence[Story], int]:
    """Newest day first, best story first within a day. Also returns the total."""
    total = await session.scalar(select(func.count()).select_from(Story).where(*filters))
    day = func.date_trunc("day", func.timezone(time_zone, Story.last_updated))
    rows = await session.scalars(
        with_details(select(Story))
        .outerjoin(Feedback, Feedback.story_id == Story.id)
        .where(*filters)
        .order_by(day.desc(), score(await load_interest(session)).desc(), Story.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return rows.all(), total or 0


async def top_stories(
    session: AsyncSession,
    *,
    hours: float,
    limit: int,
    filters: Sequence[ColumnElement[bool]] = (),
) -> Sequence[Story]:
    """The best recent stories, without those the user disliked."""
    since = datetime.now(UTC) - timedelta(hours=hours)
    rows = await session.scalars(
        with_details(select(Story))
        .outerjoin(Feedback, Feedback.story_id == Story.id)
        .where(Story.last_updated >= since, Feedback.rating.is_distinct_from(-1), *filters)
        .order_by(score(await load_interest(session)).desc(), Story.id.desc())
        .limit(limit)
    )
    return rows.all()


def story_categories(story: Story) -> list[Category]:
    """Categories of all its articles, in the user's order."""
    unique = {c.id: c for article in story.articles for c in article.categories}
    if any(not c.is_fallback for c in unique.values()):  # "Other" only when nothing else fits
        unique = {key: c for key, c in unique.items() if not c.is_fallback}
    return sorted(unique.values(), key=lambda c: (c.sort_order, c.id))


def lead_article(story: Story) -> Article:
    """What the headline links to: the most trusted source, then the newest article."""
    return max(story.articles, key=lambda a: (a.source.weight, a.published_at))
