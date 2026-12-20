"""API client with the test database and a fake re-sort runner."""

from collections.abc import AsyncIterator

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.db import get_session
from app.main import app
from app.models import ArticleCategory
from app.services.resort import ResortRunner, get_resort_runner
from tests.conftest import World


class FakeResort(ResortRunner):
    def __init__(self) -> None:
        super().__init__()
        self.triggers = 0

    def trigger(self) -> None:
        self.triggers += 1


@pytest.fixture
def resort() -> FakeResort:
    return FakeResort()


@pytest.fixture
async def api(
    world: World, resort: FakeResort, settings: Settings
) -> AsyncIterator[httpx.AsyncClient]:
    async def session() -> AsyncIterator[AsyncSession]:
        async with world.sessions() as db:
            yield db

    app.dependency_overrides[get_session] = session
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_resort_runner] = lambda: resort
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    app.dependency_overrides.clear()


async def link(world: World, article_id: int, *slugs: str) -> None:
    async with world.sessions() as session:
        session.add_all(
            ArticleCategory(article_id=article_id, category_id=world.ids[slug], confidence=1)
            for slug in slugs
        )
        await session.commit()
