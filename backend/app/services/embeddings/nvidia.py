"""NVIDIA-hosted embedding models."""

from collections.abc import Sequence

import httpx

from app.services.embeddings.base import EmbeddingResult, TextKind
from app.services.llm.base import TransientError
from app.services.llm.http import post_json
from app.services.llm.openai_compatible import NVIDIA_BASE_URL


class NvidiaEmbeddings:
    def __init__(self, *, model: str, api_key: str, client: httpx.AsyncClient) -> None:
        self.name = "nvidia"
        self.model = model
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self._client = client

    async def embed(self, texts: Sequence[str], kind: TextKind) -> EmbeddingResult:
        body = {
            "model": self.model,
            "input": list(texts),
            "input_type": "query" if kind is TextKind.QUERY else "passage",
            "encoding_format": "float",
            "truncate": "END",
        }
        data = await post_json(self._client, f"{NVIDIA_BASE_URL}/embeddings", self._headers, body)
        try:
            rows = sorted(data["data"], key=lambda row: row["index"])
            vectors = [row["embedding"] for row in rows]
            tokens = (data.get("usage") or {}).get("prompt_tokens") or 0
        except (AttributeError, KeyError, TypeError) as exc:
            raise TransientError("unexpected response shape") from exc
        return EmbeddingResult(vectors, tokens)
