from datetime import UTC, datetime, timedelta

from app.core.config import Settings
from app.models import Article
from app.services.retention import prune
from tests.conftest import World, vec


async def test_prune(world: World, settings: Settings) -> None:
    story = await world.add_story()
    old = datetime.now(UTC) - timedelta(days=90)
    values = {"fetched_at": old, "embedding": vec(1), "embedding_model": "m"}
    done = await world.add_summarized(story_id=story.id, **values)
    waiting = await world.add_article(fetched_at=old)
    recent = await world.add_summarized()
    await prune(world.sessions, settings)
    async with world.sessions() as session:
        pruned = await session.get_one(Article, done.id)
        assert (pruned.raw_text, pruned.embedding_model) == ("", None)
        assert (await session.get_one(Article, waiting.id)).raw_text == "Body"
        assert (await session.get_one(Article, recent.id)).raw_text == "Body"
