"""Default categories and sources. Safe to run repeatedly: python -m app.seed"""

import asyncio
import logging
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from app.core.db import SessionFactory, get_engine, get_session_factory
from app.core.logging import setup_logging
from app.models import Category, Source

logger = logging.getLogger(__name__)

DEFAULT_CATEGORIES: list[dict[str, Any]] = [
    {
        "name": "AI",
        "slug": "ai",
        "description": "Artificial intelligence: models, research, AI companies and AI policy.",
        "keywords": ["machine learning", "LLM", "OpenAI", "Anthropic", "Gemini"],
        "icon": "sparkles",
        "color": "#8b5cf6",
    },
    {
        "name": "Tech",
        "slug": "tech",
        "description": "Technology products, software, gadgets, startups and internet companies.",
        "keywords": ["software", "smartphone", "startup", "cybersecurity"],
        "icon": "cpu",
        "color": "#3b82f6",
    },
    {
        "name": "Sports",
        "slug": "sports",
        "description": "Matches, results, transfers, athletes and tournaments in any sport.",
        "keywords": ["football", "cricket", "basketball", "Olympics"],
        "icon": "trophy",
        "color": "#22c55e",
    },
    {
        "name": "World",
        "slug": "world",
        "description": "International politics, conflict, diplomacy and major events.",
        "keywords": ["election", "war", "diplomacy", "United Nations"],
        "icon": "globe",
        "color": "#ef4444",
    },
    {
        "name": "Business",
        "slug": "business",
        "description": "Economy, markets, companies, trade and personal finance.",
        "keywords": ["economy", "stocks", "inflation", "trade"],
        "icon": "briefcase",
        "color": "#f59e0b",
    },
    {
        "name": "Science",
        "slug": "science",
        "description": "Scientific discoveries, space, health, climate and nature.",
        "keywords": ["research", "space", "medicine", "climate"],
        "icon": "flask",
        "color": "#14b8a6",
    },
    {
        "name": "Nepal",
        "slug": "nepal",
        "description": "News about Nepal or Nepali people, on any subject.",
        "keywords": ["Kathmandu", "Nepali"],
        "icon": "mountain",
        "color": "#dc2626",
    },
    {
        "name": "Other",
        "slug": "other",
        "description": "Everything that fits no other category.",
        "keywords": [],
        "icon": "inbox",
        "color": "#6b7280",
        "is_fallback": True,
    },
]

# name, feed URL, slug of the category the source mostly covers
DEFAULT_SOURCES: list[tuple[str, str, str | None]] = [
    ("ESPN", "https://www.espn.com/espn/rss/news", "sports"),
    ("ESPNcricinfo", "https://www.espncricinfo.com/rss/content/story/feeds/0.xml", "sports"),
    ("TechCrunch", "https://techcrunch.com/feed/", "tech"),
    ("The Verge", "https://www.theverge.com/rss/index.xml", "tech"),
    ("Ars Technica", "https://feeds.arstechnica.com/arstechnica/index", "tech"),
    ("MIT Technology Review", "https://www.technologyreview.com/feed/", "ai"),
    ("BBC World", "https://feeds.bbci.co.uk/news/world/rss.xml", "world"),
    ("BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml", "business"),
    ("ScienceDaily", "https://www.sciencedaily.com/rss/top/science.xml", "science"),
    ("The Kathmandu Post", "https://kathmandupost.com/rss", "nepal"),
    ("OnlineKhabar English", "https://english.onlinekhabar.com/feed", "nepal"),
    ("Nepali Times", "https://www.nepalitimes.com/feed", "nepal"),
]


async def seed(sessions: SessionFactory) -> None:
    async with sessions() as session:
        # Only into an empty table, so categories the user deleted stay deleted.
        if not await session.scalar(select(func.count()).select_from(Category)):
            session.add_all(
                Category(**values, sort_order=position)
                for position, values in enumerate(DEFAULT_CATEGORIES, start=1)
            )
            await session.flush()

        rows = await session.execute(select(Category.slug, Category.id))
        ids = {row.slug: row.id for row in rows}
        await session.execute(
            insert(Source)
            .values(
                [
                    {"name": name, "url": url, "default_category_id": ids.get(slug or "")}
                    for name, url, slug in DEFAULT_SOURCES
                ]
            )
            .on_conflict_do_nothing(index_elements=[Source.url])
        )
        await session.commit()


async def main() -> None:
    setup_logging()
    try:
        await seed(get_session_factory())
    finally:
        await get_engine().dispose()
    logger.info("Seed data is in place")


if __name__ == "__main__":
    asyncio.run(main())
