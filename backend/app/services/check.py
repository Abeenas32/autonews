"""Fact check: does a summary say only what its article says? One LLM call per summary."""

from pydantic import field_validator

from app.services.llm.base import LLMSchema, Prompt
from app.services.llm.prompts import render
from app.services.llm.router import LLMRouter
from app.services.summarize import MAX_PROMPT_CHARS, SummaryOutput

MAX_CLAIMS = 5


class CheckOutput(LLMSchema):
    supported: bool
    unsupported_claims: list[str]

    @field_validator("unsupported_claims")
    @classmethod
    def _clean(cls, value: list[str]) -> list[str]:
        cleaned = (" ".join(claim.split())[:200] for claim in value)
        return [claim for claim in cleaned if claim][:MAX_CLAIMS]

    @property
    def problems(self) -> list[str]:
        """The claims to fix. A "false" without claims names nothing to fix, so it passes."""
        return [] if self.supported else self.unsupported_claims


def build_check_prompt(*, title: str, text: str, summary: SummaryOutput) -> Prompt:
    return render(
        "check_summary_v1",
        title=title,
        text=text[:MAX_PROMPT_CHARS],
        headline=summary.headline,
        intro=summary.intro,
    )


async def check_summary(
    router: LLMRouter, *, title: str, text: str, summary: SummaryOutput
) -> CheckOutput:
    """Raises LLMOutputError or LLMUnavailableError like any structured call."""
    prompt = build_check_prompt(title=title, text=text, summary=summary)
    return await router.complete(prompt, CheckOutput, "check_summary")
