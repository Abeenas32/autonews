"""Embeddings on this machine. Needs: pip install -e ".[local]"."""

import asyncio
from collections.abc import Sequence
from typing import Any

from app.services.embeddings.base import EmbeddingResult, TextKind
from app.services.llm.base import ProviderError


class LocalEmbeddings:
    def __init__(self, *, model: str) -> None:
        self.name = "local"
        self.model = model
        self._encoder: Any = None

    def _run(self, texts: Sequence[str], kind: TextKind) -> list[list[float]]:
        if self._encoder is None:
            try:
                from fastembed import TextEmbedding
            except ImportError as exc:
                raise ProviderError('fastembed is missing: pip install -e ".[local]"') from exc
            self._encoder = TextEmbedding(self.model)
        encode = (
            self._encoder.query_embed if kind is TextKind.QUERY else self._encoder.passage_embed
        )
        return [vector.tolist() for vector in encode(list(texts))]

    async def embed(self, texts: Sequence[str], kind: TextKind) -> EmbeddingResult:
        return EmbeddingResult(await asyncio.to_thread(self._run, texts, kind))
