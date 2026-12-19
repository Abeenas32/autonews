from sqlalchemy import func, select

from app.core.db import SessionFactory
from app.models import Category, Source
from app.seed import DEFAULT_CATEGORIES, DEFAULT_SOURCES, seed


async def test_seed_twice_keeps_user_changes(sessions: SessionFactory) -> None:
    await seed(sessions)
    async with sessions() as session:
        tech = (await session.scalars(select(Category).where(Category.slug == "tech"))).one()
        source = (await session.scalars(select(Source).where(Source.name == "ESPN"))).one()
        await session.delete(tech)
        source.enabled = False
        await session.commit()
    await seed(sessions)
    async with sessions() as session:
        categories = await session.scalar(select(func.count()).select_from(Category))
        sources = (await session.scalars(select(Source))).all()
    assert categories == len(DEFAULT_CATEGORIES) - 1
    assert len(sources) == len(DEFAULT_SOURCES)
    assert [s.name for s in sources if not s.enabled] == ["ESPN"]
