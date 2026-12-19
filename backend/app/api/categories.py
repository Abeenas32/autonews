"""Category endpoints. Changes that affect sorting trigger a background re-sort."""

from fastapi import APIRouter, HTTPException
from sqlalchemy import func, insert, literal, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ResortDep, SessionDep
from app.models import Article, ArticleCategory, Category
from app.schemas.categories import (
    CategoryCreate,
    CategoryOrder,
    CategoryOut,
    CategoryUpdate,
    ResortStatus,
)
from app.services.resort import ResortRunner
from app.utils.slugs import slugify

router = APIRouter(prefix="/categories", tags=["categories"])

# Fields the categorizer sees; icon and color changes need no re-sort.
SORTING_FIELDS = frozenset({"name", "description", "keywords", "enabled"})


async def _get(session: AsyncSession, category_id: int) -> Category:
    category = await session.get(Category, category_id)
    if category is None:
        raise HTTPException(404, "Category not found")
    return category


async def _commit(session: AsyncSession) -> None:
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(409, "A category with this name already exists") from exc


async def _list(session: AsyncSession) -> list[Category]:
    return list(await session.scalars(select(Category).order_by(Category.sort_order, Category.id)))


@router.get("", response_model=list[CategoryOut])
async def list_categories(session: SessionDep) -> object:
    return await _list(session)


@router.post("", response_model=CategoryOut, status_code=201)
async def create_category(body: CategoryCreate, session: SessionDep, resort: ResortDep) -> object:
    slug = slugify(body.name)
    if not slug:
        raise HTTPException(422, "Name must contain letters or digits")
    last = await session.scalar(select(func.max(Category.sort_order)).where(~Category.is_fallback))
    category = Category(**body.model_dump(), slug=slug, sort_order=(last or 0) + 1)
    # Keep "Other" last if it was last.
    fallback = await session.scalar(select(Category).where(Category.is_fallback))
    if fallback is not None and fallback.sort_order == category.sort_order:
        fallback.sort_order += 1
    session.add(category)
    await _commit(session)
    await session.refresh(category)
    resort.trigger()
    return category


@router.put("/order", response_model=list[CategoryOut])
async def reorder_categories(body: CategoryOrder, session: SessionDep) -> object:
    categories = {category.id: category for category in await _list(session)}
    if sorted(body.ids) != sorted(categories):
        raise HTTPException(422, "ids must contain every category exactly once")
    for position, category_id in enumerate(body.ids, start=1):
        categories[category_id].sort_order = position
    await session.commit()
    return [categories[category_id] for category_id in body.ids]


def _status(resort: ResortRunner) -> ResortStatus:
    last = resort.last_result
    return ResortStatus(
        running=resort.running,
        last_updated=last.updated if last else None,
        last_failed=last.failed if last else None,
    )


@router.post("/resort", response_model=ResortStatus, status_code=202)
async def resort_articles(resort: ResortDep) -> object:
    resort.trigger()
    return _status(resort)


@router.get("/resort", response_model=ResortStatus)
async def resort_status(resort: ResortDep) -> object:
    return _status(resort)


@router.patch("/{category_id}", response_model=CategoryOut)
async def update_category(
    category_id: int, body: CategoryUpdate, session: SessionDep, resort: ResortDep
) -> object:
    category = await _get(session, category_id)
    changes = {
        field: value
        for field, value in body.model_dump(exclude_unset=True).items()
        if getattr(category, field) != value
    }
    if category.is_fallback and changes.get("enabled") is False:
        raise HTTPException(409, "The fallback category cannot be disabled")
    for field, value in changes.items():
        setattr(category, field, value)
    await _commit(session)
    if SORTING_FIELDS & changes.keys() and not category.is_fallback:
        resort.trigger()
    return category


@router.delete("/{category_id}", status_code=204)
async def delete_category(category_id: int, session: SessionDep) -> None:
    category = await _get(session, category_id)
    if category.is_fallback:
        raise HTTPException(409, "The fallback category cannot be deleted")
    await session.delete(category)
    await session.flush()
    # Articles that were only in this category move to the fallback.
    fallback_id = await session.scalar(select(Category.id).where(Category.is_fallback))
    if fallback_id is not None:
        orphans = select(Article.id, literal(fallback_id), literal(1.0)).where(
            Article.summarized_hash.is_not(None),
            ~select(ArticleCategory).where(ArticleCategory.article_id == Article.id).exists(),
        )
        await session.execute(
            insert(ArticleCategory).from_select(
                ["article_id", "category_id", "confidence"], orphans
            )
        )
    await session.commit()
