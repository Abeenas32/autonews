import json
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import httpx
import pytest
import respx
from pydantic import SecretStr

from app.core.config import Settings
from app.services.categorize import CategorizeOutput
from app.services.llm.base import (
    AuthError,
    LLMOutputError,
    LLMSchema,
    LLMUnavailableError,
    Prompt,
    ProviderError,
    TransientError,
    extract_json,
)
from app.services.llm.factory import llm_router
from app.services.llm.gemini import GeminiProvider
from app.services.llm.openai_compatible import OpenAICompatibleProvider
from app.services.llm.prompts import render
from app.services.llm.router import LLMRouter
from app.services.summarize import SummaryOutput
from tests.conftest import FakeProvider, MemoryCallLog

PROMPT = Prompt(system="s", user="u")
MakeRouter = Callable[..., LLMRouter]


class Answer(LLMSchema):
    value: int


GOOD = '{"value": 1}'


async def ask(router: LLMRouter) -> Answer:
    return await router.complete(PROMPT, Answer, "test")


async def test_first_provider_answers(make_router: MakeRouter, call_log: MemoryCallLog) -> None:
    second = FakeProvider(name="b")
    assert (await ask(make_router(FakeProvider(GOOD), second, price=(1, 5)))).value == 1
    assert second.prompts == []
    [call] = call_log.calls
    assert (call.purpose, call.ok, call.tokens_in) == ("test", True, 100)
    assert call.cost_usd == Decimal("0.0002")


async def test_bad_output_is_retried_with_the_reason(
    make_router: MakeRouter, call_log: MemoryCallLog
) -> None:
    provider = FakeProvider('{"value": "many"}', GOOD)
    assert (await ask(make_router(provider))).value == 1
    assert "value:" in provider.prompts[1].system
    assert [call.ok for call in call_log.calls] == [False, True]


async def test_bad_output_twice_moves_on(make_router: MakeRouter) -> None:
    router = make_router(FakeProvider("no", "no"), FakeProvider(GOOD, name="b"))
    assert (await ask(router)).value == 1


async def test_bad_output_everywhere_blames_the_input(make_router: MakeRouter) -> None:
    router = make_router(FakeProvider("no", "no"))
    with pytest.raises(LLMOutputError):
        await ask(router)
    assert router.available


async def test_transient_errors_are_retried(make_router: MakeRouter) -> None:
    router = make_router(FakeProvider(TransientError("x"), TransientError("x"), GOOD))
    assert (await ask(router)).value == 1


async def test_long_retry_after_falls_back_at_once(make_router: MakeRouter) -> None:
    first = FakeProvider(TransientError("quota", retry_after=3600))
    assert (await ask(make_router(first, FakeProvider(GOOD, name="b")))).value == 1
    assert len(first.prompts) == 1


async def test_bad_key_disables_the_provider(make_router: MakeRouter) -> None:
    first = FakeProvider(AuthError("401"))
    router = make_router(first, FakeProvider(GOOD, GOOD, name="b"))
    await ask(router)
    await ask(router)
    assert len(first.prompts) == 1


async def test_repeated_failures_disable_the_provider(make_router: MakeRouter) -> None:
    router = make_router(FakeProvider(*[ProviderError("400")] * 3))
    for _ in range(3):
        assert router.available
        with pytest.raises(LLMUnavailableError):
            await ask(router)
    assert not router.available


@pytest.mark.parametrize(
    "text", [GOOD, f"```json\n{GOOD}\n```", f"<think>{{hmm}}</think>\n{GOOD}", f"Sure: {GOOD}"]
)
def test_extract_json(text: str) -> None:
    assert extract_json(text) == GOOD


CHAT = {
    "choices": [{"message": {"content": GOOD}}],
    "usage": {"prompt_tokens": 7, "completion_tokens": 3},
}


def openai_provider(client: httpx.AsyncClient) -> OpenAICompatibleProvider:
    return OpenAICompatibleProvider(
        name="nvidia", model="m", base_url="https://llm.test/v1", api_key="k", client=client
    )


@respx.mock
async def test_openai_compatible_request_and_response() -> None:
    route = respx.post("https://llm.test/v1/chat/completions").respond(json=CHAT)
    async with httpx.AsyncClient() as client:
        result = await openai_provider(client).generate(PROMPT, {"type": "object"})
    assert (result.text, result.tokens_in, result.tokens_out) == (GOOD, 7, 3)
    request = route.calls.last.request
    assert request.headers["authorization"] == "Bearer k"
    body = json.loads(request.content)
    assert body["response_format"]["json_schema"]["schema"] == {"type": "object"}


@respx.mock
async def test_schema_moves_into_the_prompt_when_not_supported() -> None:
    route = respx.post("https://llm.test/v1/chat/completions").mock(
        side_effect=[httpx.Response(400)] + [httpx.Response(200, json=CHAT)] * 2
    )
    async with httpx.AsyncClient() as client:
        provider = openai_provider(client)
        await provider.generate(PROMPT, {"type": "object"})
        await provider.generate(PROMPT, {"type": "object"})
    assert route.call_count == 3  # the failed attempt is not repeated
    body = json.loads(route.calls.last.request.content)
    assert "response_format" not in body
    assert "JSON Schema" in body["messages"][0]["content"]


@pytest.mark.parametrize(
    ("status", "error"), [(401, AuthError), (429, TransientError), (503, TransientError)]
)
@respx.mock
async def test_http_errors_are_mapped(status: int, error: type[Exception]) -> None:
    respx.post("https://llm.test/v1/chat/completions").respond(status, headers={"retry-after": "5"})
    async with httpx.AsyncClient() as client:
        with pytest.raises(error) as caught:
            await openai_provider(client).generate(PROMPT, {})
    if isinstance(caught.value, TransientError):
        assert caught.value.retry_after == 5


THOUGHT = {"parts": [{"text": "hm", "thought": True}, {"text": GOOD}]}


@pytest.mark.parametrize(
    ("data", "text"),
    [
        ({"candidates": [{"content": THOUGHT}]}, GOOD),
        ({"promptFeedback": {"blockReason": "SAFETY"}}, ""),
    ],
)
@respx.mock
async def test_gemini(data: dict[str, Any], text: str) -> None:
    route = respx.post(host="generativelanguage.googleapis.com").respond(json=data)
    async with httpx.AsyncClient() as client:
        provider = GeminiProvider(model="g", api_key="secret", client=client)
        assert (await provider.generate(PROMPT, {"type": "object"})).text == text
    request = route.calls.last.request
    assert request.url.path.endswith("/models/g:generateContent")
    assert "secret" not in str(request.url)


async def test_providers_without_a_key_are_skipped(
    settings: Settings, call_log: MemoryCallLog
) -> None:
    async with llm_router(settings, call_log) as router:
        assert not router.available
    groq_only = settings.model_copy(update={"groq_api_key": SecretStr("k")})
    async with llm_router(groq_only, call_log) as router:
        assert router.available


async def test_unknown_provider_name_is_an_error(
    settings: Settings, call_log: MemoryCallLog
) -> None:
    with pytest.raises(ValueError, match="typo"):
        async with llm_router(settings.model_copy(update={"llm_providers": "typo"}), call_log):
            pass


def test_prompt_values_are_not_expanded_and_the_boundary_is_random() -> None:
    values = {"categories": "c", "items": "costs $boundary or $100"}
    first, second = render("categorize_v1", **values), render("categorize_v1", **values)
    assert "costs $boundary or $100" in first.user
    assert first.user.splitlines()[0] in first.system
    assert first.user.splitlines()[0] != second.user.splitlines()[0]


def assert_strict(node: Any) -> None:
    if isinstance(node, dict):
        if node.get("type") == "object":
            assert node["additionalProperties"] is False
            assert set(node["required"]) == set(node["properties"])
        for value in node.values():
            assert_strict(value)
    elif isinstance(node, list):
        for value in node:
            assert_strict(value)


@pytest.mark.parametrize("schema", [SummaryOutput, CategorizeOutput])
def test_schemas_fit_strict_json_mode(schema: type[LLMSchema]) -> None:
    assert_strict(schema.model_json_schema())


def _sse(*events: object) -> str:
    return "".join(f"data: {json.dumps(event)}\n\n" for event in events) + "data: [DONE]\n\n"


@respx.mock
async def test_openai_compatible_stream() -> None:
    respx.post("https://x.test/chat/completions").respond(
        text=_sse(
            {"choices": [{"delta": {"role": "assistant"}}]},
            {"choices": [{"delta": {"content": "Hi"}}]},
            {"choices": [], "usage": {"prompt_tokens": 5, "completion_tokens": 2}},
        )
    )
    async with httpx.AsyncClient() as client:
        provider = OpenAICompatibleProvider(
            name="x", model="m", base_url="https://x.test", api_key="k", client=client
        )
        parts = [part async for part in provider.stream(PROMPT)]
    assert "".join(part.text for part in parts) == "Hi"
    assert (parts[-1].tokens_in, parts[-1].tokens_out) == (5, 2)


@respx.mock
async def test_gemini_stream_and_errors() -> None:
    event = {"candidates": [{"content": {"parts": [{"text": "Hi"}]}}]}
    route = respx.post(url__regex=r".*:streamGenerateContent\?alt=sse$")
    route.side_effect = [httpx.Response(200, text=_sse(event)), httpx.Response(429)]
    async with httpx.AsyncClient() as client:
        provider = GeminiProvider(model="m", api_key="k", client=client)
        assert [part.text async for part in provider.stream(PROMPT)] == ["Hi"]
        with pytest.raises(TransientError):
            async for _ in provider.stream(PROMPT):
                pass
