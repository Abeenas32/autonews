"""Matches new stories against the watchlist and sends Telegram alerts."""

import logging
import re
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from html import escape

from pydantic import field_validator
from sqlalchemy import func, or_, select, update

from app.core.config import Settings
from app.core.db import SessionFactory
from app.models import Alert, Article, Story, WatchEntry
from app.services.embeddings.base import Embedder
from app.services.llm.base import LLMOutputError, LLMSchema
from app.services.llm.prompts import render
from app.services.llm.router import LLMRouter
from app.services.stories import lead_article, with_details
from app.services.telegram import Telegram, link

logger = logging.getLogger(__name__)

MAX_AGE_HOURS = 24
MAX_CHECKS_PER_RUN = 30  # protects the LLM quota from a very common watch term


class ImportanceOutput(LLMSchema):
    relevant_entries: list[int]
    importance: int
    reason: str

    @field_validator("importance")
    @classmethod
    def _clamp(cls, value: int) -> int:
        return min(max(value, 1), 5)


@dataclass
class AlertStats:
    checked: int = 0
    sent: int = 0


def mentions(term: str, text: str) -> bool:
    """Whole words only: "AI" must not match "Kuwait"."""
    words = r"\s+".join(re.escape(word) for word in term.split())
    return re.search(rf"(?<!\w){words}(?!\w)", text, re.IGNORECASE) is not None


def should_notify(importance: int, kind: str, minimum: int) -> bool:
    """Topics match far more stories than names, so they must matter more."""
    return importance >= min(minimum + (kind == "topic"), 5)


def story_text(story: Story) -> str:
    tags = {tag for article in story.articles for tag in article.tags}
    headlines = {article.headline or "" for article in story.articles}
    return "\n".join([story.title, story.summary, *sorted(headlines), ", ".join(sorted(tags))])


async def embed_topics(sessions: SessionFactory, embedder: Embedder) -> None:
    async with sessions() as session:
        topics = await session.scalars(
            select(WatchEntry).where(
                WatchEntry.kind == "topic",
                or_(
                    WatchEntry.embedding.is_(None),
                    WatchEntry.embedding_model != embedder.model,
                ),
            )
        )
        for topic in topics.all():
            topic.embedding = await embedder.query(topic.term)
            topic.embedding_model = embedder.model
        await session.commit()


async def find_matches(
    sessions: SessionFactory, settings: Settings
) -> list[tuple[Story, list[WatchEntry]]]:
    """Recent stories with the entries they may be about, minus pairs already judged."""
    since = datetime.now(UTC) - timedelta(hours=MAX_AGE_HOURS)
    async with sessions() as session:
        entries = list(await session.scalars(select(WatchEntry).order_by(WatchEntry.id)))
        if not entries:
            return []
        stories = await session.scalars(
            with_details(select(Story))
            .where(
                Story.first_seen >= since,
                select(Article.id).where(Article.story_id == Story.id).exists(),
            )
            .order_by(Story.last_updated.desc())
        )
        judged = await session.execute(
            select(Alert.watchlist_id, Alert.story_id)
            .join(Story, Story.id == Alert.story_id)
            .where(Story.first_seen >= since)
        )
        similar = await session.execute(
            select(WatchEntry.id, Story.id)
            .join(Story, Story.first_seen >= since)
            .where(
                WatchEntry.kind == "topic",
                1 - Story.centroid.cosine_distance(WatchEntry.embedding)
                >= settings.topic_threshold,
            )
        )
        done = {tuple(row) for row in judged}
        close = {tuple(row) for row in similar}
        matches = []
        for story in stories:
            text = story_text(story)
            hits = [
                entry
                for entry in entries
                if (entry.id, story.id) not in done
                and ((entry.id, story.id) in close or mentions(entry.term, text))
            ]
            if hits:
                matches.append((story, hits))
    return matches


async def judge(
    router: LLMRouter, story: Story, entries: Sequence[WatchEntry], minimum: int
) -> list[Alert]:
    prompt = render(
        "importance_v1",
        entries="\n".join(
            f"{number}. {' '.join(entry.term.split())} ({entry.kind})"
            for number, entry in enumerate(entries, start=1)
        ),
        story=f"{story.title}\n{story.summary}\nReported by {story.coverage_count} source(s)",
    )
    try:
        output = await router.complete(prompt, ImportanceOutput, "importance")
    except LLMOutputError as exc:
        logger.warning("Story %s not judged: %s", story.id, exc)
        output = ImportanceOutput(relevant_entries=[], importance=1, reason="No usable answer")
    alerts = []
    for number, entry in enumerate(entries, start=1):
        importance = output.importance if number in output.relevant_entries else 0
        alerts.append(
            Alert(
                watchlist_id=entry.id,
                story_id=story.id,
                importance=importance,
                reason=output.reason[:300],
                notify=should_notify(importance, entry.kind, minimum),
            )
        )
    return alerts


def alert_message(story: Story, terms: Sequence[str]) -> str:
    sources = f"\n{story.coverage_count} sources" if story.coverage_count > 1 else ""
    title = link(lead_article(story).url, story.title[:300])
    names = escape(", ".join(terms)[:300])
    return f"🔔 <b>{names}</b>\n\n{title}\n{escape(story.summary[:1000])}{sources}"


async def send_pending(sessions: SessionFactory, telegram: Telegram) -> int:
    """One message per story, however many entries match, now or in a later run."""
    since = datetime.now(UTC) - timedelta(hours=MAX_AGE_HOURS)
    async with sessions() as session:
        rows = await session.execute(
            select(Alert.story_id, WatchEntry.term)
            .join(WatchEntry, WatchEntry.id == Alert.watchlist_id)
            .where(Alert.notify, Alert.sent_at.is_(None), Alert.created_at >= since)
            .order_by(WatchEntry.id)
        )
        terms: defaultdict[int, list[str]] = defaultdict(list)
        for story_id, term in rows:
            terms[story_id].append(term)
        already_sent = set(
            await session.scalars(
                select(Alert.story_id).where(Alert.story_id.in_(terms), Alert.sent_at.is_not(None))
            )
        )
        stories = await session.scalars(with_details(select(Story)).where(Story.id.in_(terms)))
        sent = 0
        for story in stories.all():
            if story.id not in already_sent:
                await telegram.send(alert_message(story, terms[story.id]))
                sent += 1
            # Saved right after sending: a crash may repeat one alert but never lose one.
            await session.execute(
                update(Alert)
                .where(Alert.story_id == story.id, Alert.notify, Alert.sent_at.is_(None))
                .values(sent_at=func.now())
            )
            await session.commit()
    return sent


async def run_alerts(
    sessions: SessionFactory, router: LLMRouter, telegram: Telegram, settings: Settings
) -> AlertStats:
    stats = AlertStats()
    matches = await find_matches(sessions, settings)
    if len(matches) > MAX_CHECKS_PER_RUN:
        logger.warning("%d stories match the watchlist; checking the newest", len(matches))
    for story, entries in matches[:MAX_CHECKS_PER_RUN]:
        alerts = await judge(router, story, entries, settings.alert_min_importance)
        async with sessions() as session:
            session.add_all(alerts)
            await session.commit()
        stats.checked += 1
    stats.sent = await send_pending(sessions, telegram)
    return stats
