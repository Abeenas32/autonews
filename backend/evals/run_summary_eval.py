"""Runs the summary prompt on labelled cases with a real LLM. Uses API quota.

Usage: python -m evals.run_summary_eval [--nvidia-model MODEL]
"""

import argparse
import asyncio
import json
import sys
from pathlib import Path

from pydantic import BaseModel

from app.core.config import Settings, get_settings
from app.models import Category
from app.seed import DEFAULT_CATEGORIES
from app.services.categorize import resolve_matches
from app.services.llm.base import LLMOutputError, LLMUnavailableError
from app.services.llm.call_log import CallRecord
from app.services.llm.factory import llm_router
from app.services.summarize import SummaryOutput, build_prompt

CASES = Path(__file__).with_name("summary_cases.json")


class Case(BaseModel):
    name: str
    title: str
    text: str
    expect: list[str]
    forbid: list[str] = []
    forbid_text: list[str] = []


class CollectCalls:
    def __init__(self) -> None:
        self.calls: list[CallRecord] = []

    async def record(self, call: CallRecord) -> None:
        self.calls.append(call)


def default_categories() -> list[Category]:
    return [
        Category(id=number, **{"enabled": True, "is_fallback": False, **values})
        for number, values in enumerate(DEFAULT_CATEGORIES, start=1)
    ]


def check(case: Case, output: SummaryOutput, slugs: set[str]) -> list[str]:
    problems = [f"missing category {slug}" for slug in case.expect if slug not in slugs]
    problems += [f"wrong category {slug}" for slug in case.forbid if slug in slugs]
    text = f"{output.headline} {output.intro}".lower()
    problems += [f"contains {word!r}" for word in case.forbid_text if word in text]
    if len(output.headline.split()) > 18:
        problems.append("headline too long")
    if len(output.intro.split()) > 70:
        problems.append("intro too long")
    return problems


async def main(settings: Settings) -> int:
    cases = [Case.model_validate(raw) for raw in json.loads(CASES.read_text(encoding="utf-8"))]
    categories = default_categories()
    log = CollectCalls()
    passed = 0
    async with llm_router(settings, log) as router:
        for case in cases:
            prompt = build_prompt(
                title=case.title, text=case.text, source="Eval", hint=None, categories=categories
            )
            try:
                output = await router.complete(prompt, SummaryOutput, "eval")
            except (LLMOutputError, LLMUnavailableError) as exc:
                print(f"FAIL {case.name}: {exc}")
                continue
            ids = resolve_matches(output.categories, categories)
            slugs = {c.slug for c in categories if c.id in ids}
            problems = check(case, output, slugs)
            passed += not problems
            print(f"{'FAIL' if problems else 'ok  '} {case.name}: {'; '.join(problems)}")
            print(f"     {output.headline} | {output.intro} | {sorted(slugs)} | {output.tags}")
    failed_calls = sum(not call.ok for call in log.calls)
    average = sum(call.latency_ms for call in log.calls) // max(len(log.calls), 1)
    print(f"{passed}/{len(cases)} passed, {failed_calls} failed calls, {average} ms per call")
    return 0 if passed == len(cases) else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--nvidia-model")
    args = parser.parse_args()
    chosen = get_settings()
    if args.nvidia_model:
        chosen = chosen.model_copy(update={"nvidia_model": args.nvidia_model})
    sys.exit(asyncio.run(main(chosen)))
