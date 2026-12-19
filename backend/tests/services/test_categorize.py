from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest

from app.core.config import Settings
from app.models import Category
from app.services.categorize import (
    CategorizeOutput,
    CategoryMatch,
    ItemCategories,
    describe_categories,
    resolve_matches,
    resort_recent,
)
from app.services.llm.router import LLMRouter
from tests.conftest import FakeProvider, World

MakeRouter = Callable[..., LLMRouter]


def match(slug: str, confidence: float = 0.9) -> CategoryMatch:
    return CategoryMatch(slug=slug, confidence=confidence)


CATEGORIES = [
    Category(id=1, name="Tech", slug="tech", description="Gadgets.", keywords=["phones"]),
    Category(id=2, name="Sports", slug="sports", description="", keywords=[]),
    Category(id=3, name="Other", slug="other", description="", keywords=[], is_fallback=True),
]


def test_categories_in_prompt_come_from_the_list_without_the_fallback() -> None:
    text = describe_categories(CATEGORIES)
    assert text == "- tech: Tech. Gadgets. Keywords: phones.\n- sports: Sports."


@pytest.mark.parametrize(
    ("matches", "expected"),
    [
        ([match("tech"), match("Sports", 0.6)], {1: 0.9, 2: 0.6}),
        ([match("made-up"), match("tech")], {1: 0.9}),
        ([match("tech", 0.2)], {3: 1.0}),
        ([match("other")], {3: 1.0}),
        ([], {3: 1.0}),
    ],
)
def test_resolve_matches(matches: list[CategoryMatch], expected: dict[int, float]) -> None:
    assert resolve_matches(matches, CATEGORIES) == expected


async def test_resort_fills_a_new_category(
    world: World, make_router: MakeRouter, settings: Settings
) -> None:
    now = datetime.now(UTC)
    final = await world.add_summarized(title="World Cup final", published_at=now)
    phone = await world.add_summarized(title="New phone", published_at=now - timedelta(hours=1))
    missed = await world.add_summarized(title="Missed", published_at=now - timedelta(hours=2))
    await world.add_summarized(title="Too old", published_at=now - timedelta(days=30))
    async with world.sessions() as session:
        session.add(Category(name="Cricket", slug="cricket", sort_order=4))
        await session.commit()

    provider = FakeProvider(
        CategorizeOutput(
            items=[
                ItemCategories(item=1, categories=[match("cricket"), match("sports")]),
                ItemCategories(item=2, categories=[]),
                ItemCategories(item=99, categories=[match("tech")]),
            ]
        )
    )
    stats = await resort_recent(world.sessions, make_router(provider), settings)
    assert (stats.updated, stats.failed) == (2, 1)
    assert await world.slugs_of(final.id) == {"cricket", "sports"}
    assert await world.slugs_of(phone.id) == {"other"}
    assert await world.slugs_of(missed.id) == set()
    assert "cricket" in provider.prompts[0].system
    assert "Too old" not in provider.prompts[0].user
