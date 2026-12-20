import json
import math
from collections.abc import Callable
from typing import Any

import httpx
import pytest
import respx
from pydantic import SecretStr

from app.core.config import Settings
from app.models import Article
from app.pipeline.reembed import reembed
from app.services.embed import EmbeddingModelChangedError, embed_pending
from app.services.embeddings.base import (
    Embedder,
    EmbeddingResult,
    EmbeddingUnavailableError,
    TextKind,
    Vector,
    fit,
)
from app.services.embeddings.factory import open_embedder
from app.services.embeddings.gemini import GeminiEmbeddings
from app.services.embeddings.nvidia import NvidiaEmbeddings
from app.services.llm.base import AuthError, ProviderError, TransientError
from app.utils.rate_limit import RateLimiter
from tests.conftest import FakeEmbeddings, MemoryCallLog, World, vec

MakeEmbedder = Callable[..., Embedder]


def test_fit_shortens_and_normalizes() -> None:
    vector = fit([3.0, 4.0] + [0.0] * 766 + [9.0] * 100)
    assert len(vector) == 768
    assert vector[:2] == pytest.approx([0.6, 0.8])
    assert math.hypot(*vector) == pytest.approx(1)


@pytest.mark.parametrize("bad", [[1.0] * 384, [0.0] * 768])
def test_fit_rejects_unusable_vectors(bad: Vector) -> None:
    with pytest.raises(ProviderError):
        fit(bad)


async def test_batches_and_logs(make_embedder: MakeEmbedder, call_log: MemoryCallLog) -> None:
    provider = FakeEmbeddings({})
    embedder = make_embedder(provider)
    assert len(await embedder.documents(["a", "b", "c"])) == 3
    await embedder.query("q")
    assert provider.batches == [["a", "b"], ["c"], ["q"]]
    assert provider.kinds[-1] is TextKind.QUERY
    assert [c.purpose for c in call_log.calls] == ["embed_document"] * 2 + ["embed_query"]


async def test_retries_only_temporary_errors(make_embedder: MakeEmbedder) -> None:
    assert await make_embedder(FakeEmbeddings({}, (TransientError("503"),))).query("q")
    for errors in ((AuthError("401"),), (TransientError("429", retry_after=3600),)):
        provider = FakeEmbeddings({}, errors)
        with pytest.raises(EmbeddingUnavailableError):
            await make_embedder(provider).query("q")
        assert provider.batches == []


async def test_missing_key(settings: Settings, call_log: MemoryCallLog) -> None:
    with pytest.raises(EmbeddingUnavailableError, match="NVIDIA_API_KEY"):
        async with open_embedder(settings, call_log):
            pass


@respx.mock
async def test_nvidia_request_and_order() -> None:
    rows: list[dict[str, Any]] = [
        {"index": 1, "embedding": [2.0]},
        {"index": 0, "embedding": [1.0]},
    ]
    route = respx.post("https://integrate.api.nvidia.com/v1/embeddings").respond(
        json={"data": rows, "usage": {"prompt_tokens": 7}}
    )
    async with httpx.AsyncClient() as client:
        provider = NvidiaEmbeddings(model="m", api_key="k", client=client)
        result = await provider.embed(["a", "b"], TextKind.QUERY)
    assert (result.vectors, result.tokens) == ([[1.0], [2.0]], 7)
    body = json.loads(route.calls.last.request.content)
    assert (body["input"], body["input_type"]) == (["a", "b"], "query")


@respx.mock
async def test_gemini_embeds_texts_separately() -> None:
    route = respx.post(url__regex=r".*/models/m:batchEmbedContents").respond(
        json={"embeddings": [{"values": [1.0]}, {"values": [2.0]}]}
    )
    async with httpx.AsyncClient() as client:
        provider = GeminiEmbeddings(model="m", api_key="k", client=client)
        result = await provider.embed(["a", "b"], TextKind.DOCUMENT)
    assert result.vectors == [[1.0], [2.0]]
    assert len(json.loads(route.calls.last.request.content)["requests"]) == 2


async def test_embed_pending_is_idempotent_and_keeps_finished_batches(
    world: World, make_embedder: MakeEmbedder
) -> None:
    for _ in range(3):
        await world.add_summarized()
    await world.add_article()  # not summarized yet
    provider = FakeEmbeddings({})
    embedder = make_embedder(provider)
    provider.errors = []
    assert await embed_pending(world.sessions, embedder) == 3
    assert await embed_pending(world.sessions, embedder) == 0


async def test_a_model_change_needs_reembed(world: World, make_embedder: MakeEmbedder) -> None:
    story = await world.add_story(title="A", vector=vec(1))
    changed = make_embedder(FakeEmbeddings({}, model="other"))
    with pytest.raises(EmbeddingModelChangedError, match="reembed"):
        await embed_pending(world.sessions, changed)
    assert await reembed(world.sessions, changed) == (1, 1)
    assert await embed_pending(world.sessions, changed) == 0
    async with world.sessions() as session:
        article = await session.get_one(Article, 1)
        assert (article.embedding_model, article.story_id) == ("other", story.id)


@respx.mock
async def test_gemini_retry_delay_is_read_from_the_body() -> None:
    respx.post(url__regex="batchEmbedContents").respond(
        429, json={"error": {"details": [{"retryDelay": "49.3s"}]}}
    )
    async with httpx.AsyncClient() as client:
        provider = GeminiEmbeddings(model="m", api_key="key", client=client)
        with pytest.raises(TransientError) as caught:
            await provider.embed(["a"], TextKind.DOCUMENT)
    assert caught.value.retry_after == 49.3


async def test_gemini_limit_counts_texts(
    settings: Settings, call_log: MemoryCallLog, monkeypatch: pytest.MonkeyPatch
) -> None:
    costs: list[int] = []

    async def wait(self: RateLimiter, cost: int = 1) -> None:
        costs.append(cost)

    async def embed(self: object, texts: list[str], kind: TextKind) -> EmbeddingResult:
        return EmbeddingResult([vec(1)] * len(texts))

    monkeypatch.setattr(RateLimiter, "wait", wait)
    monkeypatch.setattr(GeminiEmbeddings, "embed", embed)
    gemini = settings.model_copy(
        update={"embedding_provider": "gemini", "gemini_api_key": SecretStr("key")}
    )
    async with open_embedder(gemini, call_log) as embedder:
        await embedder.documents(["a", "b", "c"])
    assert costs == [3]
