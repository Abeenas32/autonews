"""Google Gemini embeddings (REST)."""

from collections.abc import Sequence

import httpx

from app.models.article import EMBEDDING_DIMENSIONS
from app.services.embeddings.base import EmbeddingResult, TextKind
from app.services.llm.base import TransientError
from app.services.llm.gemini import GEMINI_BASE_URL
from app.services.llm.http import post_json


class GeminiEmbeddings:
    """For gemini-embedding-2, which takes the task as a text prefix instead of a field."""

    def __init__(self, *, model: str, api_key: str, client: httpx.AsyncClient) -> None:
        self.name = "gemini"
        self.model = model
        self._url = f"{GEMINI_BASE_URL}/models/{model}:batchEmbedContents"
        self._headers = {"x-goog-api-key": api_key}
        self._client = client

    async def embed(self, texts: Sequence[str], kind: TextKind) -> EmbeddingResult:
        prefix = (
            "task: search result | query: " if kind is TextKind.QUERY else "title: none | text: "
        )
        body = {
            "requests": [
                {
                    "model": f"models/{self.model}",
                    "content": {"parts": [{"text": prefix + text}]},
                    "outputDimensionality": EMBEDDING_DIMENSIONS,
                }
                for text in texts
            ]
        }
        data = await post_json(self._client, self._url, self._headers, body)
        try:
            vectors = [row["values"] for row in data["embeddings"]]
        except (KeyError, TypeError) as exc:
            raise TransientError("unexpected response shape") from exc
        return EmbeddingResult(vectors)
