"""Turns a question into a search query and filters."""

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from pydantic import field_validator

from app.models import Category
from app.services.categorize import describe_categories
from app.services.llm.base import LLMOutputError, LLMSchema
from app.services.llm.prompts import render
from app.services.llm.router import LLMRouter
from app.services.rag.search import Filters

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Turn:
    role: str  # user or assistant
    text: str


class PlanOutput(LLMSchema):
    search_query: str
    days: int | None
    category: str | None
    broad: bool

    @field_validator("days")
    @classmethod
    def _clamp(cls, value: int | None) -> int | None:
        return None if value is None else min(max(value, 1), 365)


@dataclass(frozen=True)
class Plan:
    query: str
    filters: Filters
    broad: bool = False


async def plan_search(
    router: LLMRouter,
    question: str,
    history: Sequence[Turn],
    chosen: Filters,
    categories: Sequence[Category],
    today: date,
) -> Plan:
    """Filters the user chose always win over those read from the question."""
    conversation = "\n\n".join(
        f"{turn.role}: {turn.text}" for turn in [*history, Turn("user", question)]
    )
    prompt = render(
        "plan_search_v1",
        today=f"{today:%A}, {today.isoformat()}",
        categories=describe_categories(categories),
        conversation=conversation,
    )
    try:
        output = await router.complete(prompt, PlanOutput, "chat_plan")
    except LLMOutputError as exc:
        logger.warning("Searching for the question as it is: %s", exc)
        return Plan(question, chosen)
    known = {category.slug for category in categories}
    return Plan(
        query=output.search_query.strip() or question,
        filters=Filters(
            days=chosen.days or output.days,
            category=chosen.category or (output.category if output.category in known else None),
        ),
        broad=output.broad,
    )
