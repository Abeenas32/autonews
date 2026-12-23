"""One article through Summarizer → Checker → Categorizer, with one rewrite on a failed check.

prepare ─┬─(skipped / reused)──────────────────────────────▶ END
         └▶ summarize ─┬─(invalid output)──────────────────▶ END (failure counted)
              ▲        ├─(rewrite invalid)──▶ categorize (flagged, first summary)
              │        └▶ check ─┬─(supported / unchecked)─▶ categorize ─▶ END
              └──(unsupported, 1st draft)┘ └─(unsupported, 2nd draft)─▶ categorize (flagged)
"""

from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.core.db import SessionFactory
from app.services.check import check_summary
from app.services.llm.base import LLMOutputError, LLMUnavailableError
from app.services.llm.router import LLMRouter
from app.services.summarize import (
    Draft,
    Outcome,
    SummaryOutput,
    draft_summary,
    prepare_summary,
    record_failure,
    save_summary,
)

MAX_DRAFTS = 2  # the first summary and one rewrite

CheckStatus = Literal["ok", "flagged"] | None


class ArticleState(TypedDict, total=False):
    article_id: int
    draft: Draft
    summary: SummaryOutput
    drafts: int
    problems: list[str]
    check_status: CheckStatus
    outcome: Outcome


def build_article_graph(
    sessions: SessionFactory, router: LLMRouter
) -> CompiledStateGraph[ArticleState, None, ArticleState, ArticleState]:
    async def prepare(state: ArticleState) -> ArticleState:
        prepared = await prepare_summary(sessions, state["article_id"])
        if isinstance(prepared, Outcome):
            return {"outcome": prepared}
        return {"draft": prepared, "drafts": 0, "problems": []}

    async def summarize(state: ArticleState) -> ArticleState:
        """LLMUnavailableError passes through: the run stops, the article is not blamed."""
        try:
            summary = await draft_summary(router, state["draft"], state["problems"])
        except LLMOutputError as exc:
            if "summary" in state:  # the rewrite failed: keep the first one, flagged
                return {"drafts": state["drafts"] + 1, "check_status": "flagged"}
            return {"outcome": await record_failure(sessions, state["article_id"], exc)}
        # A rewrite clears the verdict on the old text; the check runs again.
        return {"summary": summary, "drafts": state["drafts"] + 1, "check_status": None}

    async def check(state: ArticleState) -> ArticleState:
        draft = state["draft"]
        try:
            result = await check_summary(
                router, title=draft.title, text=draft.text, summary=state["summary"]
            )
        except (LLMOutputError, LLMUnavailableError):
            return {"problems": [], "check_status": None}  # saved as unchecked
        problems = result.problems
        return {"problems": problems, "check_status": "flagged" if problems else "ok"}

    async def categorize(state: ArticleState) -> ArticleState:
        problems = state.get("problems", [])
        outcome = await save_summary(
            sessions,
            state["draft"],
            state["summary"],
            check_status=state.get("check_status"),
            check_note="; ".join(problems) if problems else None,
        )
        return {"outcome": outcome}

    def after_prepare(state: ArticleState) -> str:
        return END if "outcome" in state else "summarize"

    def after_summarize(state: ArticleState) -> str:
        if "outcome" in state:
            return END
        return "categorize" if state.get("check_status") == "flagged" else "check"

    def after_check(state: ArticleState) -> str:
        if state["problems"] and state["drafts"] < MAX_DRAFTS:
            return "summarize"
        return "categorize"

    graph = StateGraph(ArticleState)
    graph.add_node("prepare", prepare)
    graph.add_node("summarize", summarize)
    graph.add_node("check", check)
    graph.add_node("categorize", categorize)
    graph.add_edge(START, "prepare")
    graph.add_conditional_edges("prepare", after_prepare, ["summarize", END])
    graph.add_conditional_edges("summarize", after_summarize, ["check", "categorize", END])
    graph.add_conditional_edges("check", after_check, ["summarize", "categorize"])
    graph.add_edge("categorize", END)
    return graph.compile()
