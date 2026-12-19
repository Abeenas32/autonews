"""Article endpoints."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import selectinload

from app.api.deps import SessionDep
from app.models import Article, ArticleCategory, Category
from app.schemas.articles import ArticleOut, ArticlePage

router = APIRouter(prefix="/articles", tags=["articles"])


def _summarized() -> Select[Article]:
    return select(Article).where(Article.summarized_hash.is_not(None))


@router.get("", response_model=ArticlePage)
async def list_articles(
    session: SessionDep,
    category: Annotated[str | None, Query(description="Category slug")] = None,
    q: Annotated[str | None, Query(max_length=200, description="Text to find")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> object:
    """Summarized articles, newest first."""
    query = _summarized()
    if category:
        category_id = await session.scalar(select(Category.id).where(Category.slug == category))
        if category_id is None:
            raise HTTPException(404, "Category not found")
        query = query.where(
            Article.id.in_(
                select(ArticleCategory.article_id).where(ArticleCategory.category_id == category_id)
            )
        )
    if q and q.strip():
        term = q.strip()
        query = query.where(
            or_(
                *(
                    column.icontains(term, autoescape=True)
                    for column in (Article.headline, Article.intro, Article.title)
                )
            )
        )
    total = await session.scalar(select(func.count()).select_from(query.subquery()))
    articles = await session.scalars(
        query.options(selectinload(Article.source), selectinload(Article.categories))
        .order_by(Article.published_at.desc(), Article.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return {"items": articles.all(), "total": total or 0}


@router.get("/{article_id}", response_model=ArticleOut)
async def get_article(article_id: int, session: SessionDep) -> object:
    article = await session.scalar(
        _summarized()
        .where(Article.id == article_id)
        .options(selectinload(Article.source), selectinload(Article.categories))
    )
    if article is None:
        raise HTTPException(404, "Article not found")
    return article
