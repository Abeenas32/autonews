from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta

import pytest

from app.core.config import Settings
from app.models import ArticleCategory
from app.services.embeddings.base import Embedder
from app.services.llm.base import AuthError
from app.services.rag.chunk import chunk_pending, split_text
from app.services.rag.search import Filters, reciprocal_rank_fusion, search
from tests.conftest import FakeEmbeddings, World, vec

MakeEmbedder = Callable[..., Embedder]


class FakeReranker:
    """Scores texts by how often they contain a word."""

    def __init__(self, word: str | None) -> None:
        self.word = word

    async def scores(self, query: str, texts: Sequence[str]) -> list[float]:
        if self.word is None:
            raise RuntimeError("no model")
        return [float(text.count(self.word)) for text in texts]


def test_split_keeps_paragraphs_and_overlaps() -> None:
    text = "\n".join(" ".join(f"p{p}w{w}" for w in range(40)) for p in range(5))
    pieces = [piece.split() for piece in split_text(text, max_words=100, overlap=10)]
    assert all(len(piece) <= 100 for piece in pieces)
    assert pieces[1][:10] == pieces[0][-10:]
    assert {word for piece in pieces for word in piece} == set(text.split())


def test_split_cuts_a_long_paragraph() -> None:
    words = [f"w{n}" for n in range(250)]
    pieces = [piece.split() for piece in split_text(" ".join(words), max_words=100, overlap=10)]
    assert all(len(piece) <= 100 for piece in pieces)
    assert {word for piece in pieces for word in piece} == set(words)
    assert split_text("") == []


def test_rrf_prefers_agreement() -> None:
    assert reciprocal_rank_fusion([["a", "b", "c"], ["d", "b", "e"]])[0] == "b"
    assert reciprocal_rank_fusion([["a", "b"], []]) == ["a", "b"]
    assert reciprocal_rank_fusion([]) == []


async def test_search(world: World, make_embedder: MakeEmbedder, settings: Settings) -> None:
    now = datetime.now(UTC)
    rocket = await world.add_summarized(title="Rocket launch", raw_text="Falcon reached orbit")
    phone = await world.add_summarized(title="New phone", raw_text="The Pixel costs less")
    old = await world.add_summarized(
        title="Old rocket", raw_text="Falcon exploded", published_at=now - timedelta(days=20)
    )
    async with world.sessions() as session:
        session.add(
            ArticleCategory(article_id=phone.id, category_id=world.ids["tech"], confidence=1)
        )
        await session.commit()
    provider = FakeEmbeddings(
        {
            "Rocket launch": vec(1, 0.1),
            "Old rocket": vec(1, 0.2),
            "New phone": vec(0, 1),
            "spaceflight": vec(1),
            "Pixel": vec(0.1, 0, 1),
        }
    )
    embedder = make_embedder(provider)
    assert await chunk_pending(world.sessions, embedder, settings) == 3
    assert await chunk_pending(world.sessions, embedder, settings) == 0

    async def titles(query: str, filters: Filters = Filters(), **kw: FakeReranker) -> list[str]:  # noqa: B008
        found = await search(world.sessions, embedder, kw.get("reranker"), query, filters)
        return [source.title for source in found]

    assert (await titles("spaceflight"))[0] == rocket.headline  # by meaning
    assert (await titles("Pixel"))[0] == phone.headline  # by keyword
    assert old.headline not in await titles("spaceflight", Filters(days=7))
    assert await titles("spaceflight", Filters(category="tech")) == [phone.headline]
    assert (await titles("spaceflight", reranker=FakeReranker("exploded")))[0] == old.headline
    assert (await titles("spaceflight", reranker=FakeReranker(None)))[0] == rocket.headline

    provider.errors = [AuthError("401")]
    assert await titles("what does the Pixel cost?") == [phone.headline]  # keywords only


async def test_one_article_cannot_fill_the_results(
    world: World, make_embedder: MakeEmbedder, settings: Settings
) -> None:
    await world.add_summarized(title="Long", raw_text="\n".join(["rocket " * 290] * 5))
    await world.add_summarized(title="Short", raw_text="A rocket")
    embedder = make_embedder(FakeEmbeddings({}))
    await chunk_pending(world.sessions, embedder, settings)
    found = await search(world.sessions, None, None, "rocket", Filters())
    assert sorted(source.title for source in found) == ["Long", "Long", "Short"]


@pytest.mark.parametrize("query", ["", "the of", "a & b | !c:*", "'; DROP TABLE articles; --"])
async def test_odd_queries_are_harmless(world: World, query: str) -> None:
    assert await search(world.sessions, None, None, query, Filters()) == []
