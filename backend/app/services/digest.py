"""The daily Telegram digest."""

from collections.abc import Sequence
from datetime import UTC, date, datetime
from html import escape
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.core.config import Settings
from app.core.db import SessionFactory
from app.models import Article, Category, Digest, Story
from app.services.stories import lead_article, story_categories, top_stories
from app.services.telegram import Telegram, link, pack

DIGEST_HOURS = 24
DIGEST_STORIES = 10


def _entry(story: Story) -> str:
    article = lead_article(story)
    source = article.source.name
    if story.coverage_count > 1:
        source += f" and {story.coverage_count - 1} more"
    # Cut before escaping, so an entity such as &amp; is never split.
    return (
        f"• {link(article.url, story.title[:300])}\n"
        f"{escape(story.summary[:700])}\n<i>{escape(source)}</i>"
    )


def build_digest(stories: Sequence[Story], day: date) -> list[str]:
    """Messages with the stories grouped by their first category, in the user's order."""
    blocks = [f"<b>Your news for {day:%A}, {day.day} {day:%B}</b>"]
    if not stories:
        return [f"{blocks[0]}\n\nNo new stories in the last 24 hours."]
    groups: dict[int, tuple[Category | None, list[Story]]] = {}
    for story in stories:
        category = next(iter(story_categories(story)), None)
        groups.setdefault(category.id if category else 0, (category, []))[1].append(story)
    for category, members in sorted(
        groups.values(), key=lambda group: group[0].sort_order if group[0] else 10**6
    ):
        entries = [_entry(story) for story in members]
        entries[0] = f"<b>{escape(category.name if category else 'Other')}</b>\n\n{entries[0]}"
        blocks += entries
    return pack(blocks)


async def send_digest(
    sessions: SessionFactory, telegram: Telegram, settings: Settings, *, force: bool = False
) -> bool:
    """Returns False when today's digest was already sent."""
    today = datetime.now(UTC).astimezone(ZoneInfo(settings.news_time_zone)).date()
    async with sessions() as session:
        if not force and await session.get(Digest, today) is not None:
            return False
        stories = await top_stories(
            session,
            hours=DIGEST_HOURS,
            limit=DIGEST_STORIES,
            filters=[select(Article.id).where(Article.story_id == Story.id).exists()],
        )
        for message in build_digest(stories, today):
            await telegram.send(message)
        await session.execute(insert(Digest).values(day=today).on_conflict_do_nothing())
        await session.commit()
    return True
