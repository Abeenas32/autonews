"""Compares the linear summary with the agents' summary + fact check + one rewrite.

Runs both on the labelled summary cases with a real LLM and reports quality (case checks
passed, summaries the checker flagged and fixed), LLM calls, tokens and time. Uses API
quota: about three calls per case.

Usage: python -m evals.run_agent_eval
"""

import asyncio
import json
import sys
import time
from dataclasses import dataclass

from app.core.config import Settings, get_settings
from app.services.categorize import resolve_matches
from app.services.check import check_summary
from app.services.llm.base import LLMOutputError, LLMUnavailableError
from app.services.llm.factory import llm_router
from app.services.llm.router import LLMRouter
from app.services.summarize import SummaryOutput, build_prompt, with_feedback
from evals.run_summary_eval import CASES, Case, CollectCalls, check, default_categories


@dataclass
class Path:
    name: str
    passed: int = 0
    flagged: int = 0
    fixed: int = 0
    calls: int = 0
    tokens: int = 0
    seconds: float = 0.0

    def row(self, cases: int) -> str:
        return (
            f"{self.name:<8} {self.passed:>3}/{cases}  {self.flagged:>7}  {self.fixed:>5}  "
            f"{self.calls:>5}  {self.tokens:>7}  {self.seconds:>6.1f}"
        )


async def checked(
    router: LLMRouter, case: Case, first: SummaryOutput, report: Path
) -> SummaryOutput:
    """The agent path after the first draft: check, rewrite once, check again."""
    try:
        verdict = await check_summary(router, title=case.title, text=case.text, summary=first)
    except LLMOutputError:
        return first  # unchecked, as in the pipeline
    if not verdict.problems:
        return first
    report.flagged += 1
    print(f"     flagged: {verdict.problems}")
    prompt = build_prompt(
        title=case.title, text=case.text, source="Eval", hint=None, categories=default_categories()
    )
    try:
        rewrite = await router.complete(
            with_feedback(prompt, verdict.problems), SummaryOutput, "eval"
        )
    except LLMOutputError:
        return first
    try:
        again = await check_summary(router, title=case.title, text=case.text, summary=rewrite)
    except LLMOutputError:
        return rewrite
    report.fixed += not again.problems
    return rewrite


def score(case: Case, output: SummaryOutput) -> list[str]:
    categories = default_categories()
    ids = resolve_matches(output.categories, categories)
    return check(case, output, {c.slug for c in categories if c.id in ids})


async def main(settings: Settings) -> int:
    cases = [Case.model_validate(raw) for raw in json.loads(CASES.read_text(encoding="utf-8"))]
    linear, agents = Path("linear"), Path("agents")
    log = CollectCalls()
    async with llm_router(settings, log) as router:
        for case in cases:
            prompt = build_prompt(
                title=case.title,
                text=case.text,
                source="Eval",
                hint=None,
                categories=default_categories(),
            )
            for path in (linear, agents):
                before, started = len(log.calls), time.monotonic()
                try:
                    output = await router.complete(prompt, SummaryOutput, "eval")
                    if path is agents:
                        output = await checked(router, case, output, agents)
                except (LLMOutputError, LLMUnavailableError) as exc:
                    print(f"FAIL {path.name} {case.name}: {exc}")
                    continue
                finally:
                    path.seconds += time.monotonic() - started
                    new_calls = log.calls[before:]
                    path.calls += len(new_calls)
                    path.tokens += sum(c.tokens_in + c.tokens_out for c in new_calls)
                problems = score(case, output)
                path.passed += not problems
                if problems:
                    print(f"FAIL {path.name} {case.name}: {'; '.join(problems)}")

    print("\npath     passed  flagged  fixed  calls   tokens  seconds")
    print(linear.row(len(cases)))
    print(agents.row(len(cases)))
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main(get_settings())))
