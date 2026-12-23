"""Cross-encoder reranking.

Runs the model with ONNX instead of PyTorch, which would not fit into the 512 MB of the
free API host. Running this module downloads the model: python -m app.services.rag.rerank
"""

import asyncio
import logging
from collections.abc import Sequence
from functools import lru_cache
from typing import Any, Protocol

from app.core.config import get_settings

logger = logging.getLogger(__name__)

MODEL = "Xenova/ms-marco-MiniLM-L-6-v2"


class Reranker(Protocol):
    async def scores(self, query: str, texts: Sequence[str]) -> list[float]: ...


class LocalReranker:
    def __init__(self) -> None:
        self._encoder: Any = None
        self._lock = asyncio.Lock()

    def load(self) -> None:
        if self._encoder is None:
            from fastembed.rerank.cross_encoder import TextCrossEncoder

            # One thread and small batches keep the memory peak low.
            self._encoder = TextCrossEncoder(MODEL, threads=1)

    def _run(self, query: str, texts: Sequence[str]) -> list[float]:
        self.load()
        return [float(score) for score in self._encoder.rerank(query, list(texts), batch_size=4)]

    async def scores(self, query: str, texts: Sequence[str]) -> list[float]:
        async with self._lock:
            return await asyncio.to_thread(self._run, query, texts)


@lru_cache
def get_reranker() -> Reranker | None:
    """None when switched off; search then keeps the order of the hybrid merge."""
    return LocalReranker() if get_settings().reranker == "local" else None


if __name__ == "__main__":
    LocalReranker().load()
