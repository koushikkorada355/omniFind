"""Embedding providers (Step 4C).

Indexing depends only on the EmbeddingProvider protocol, so the model or
vendor can be swapped without touching the indexing pipeline.
"""

import time
from typing import Protocol

from google import genai
from google.genai import types

from app.core.config import settings


class EmbeddingError(Exception):
    pass


class EmbeddingProvider(Protocol):
    model: str
    dim: int

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...
    def embed_query(self, text: str) -> list[float]: ...


class GeminiEmbeddingProvider:
    """Gemini embeddings via the google-genai SDK, with bounded retries."""

    def __init__(self, api_key: str | None = None, client=None, retries: int = 3):
        self.model = settings.embedding_model
        self.dim = settings.embedding_dim
        self._retries = retries
        key = api_key if api_key is not None else settings.google_api_key
        self._client = client or genai.Client(api_key=key or None)

    def _embed(self, texts: list[str], task_type: str) -> list[list[float]]:
        if not texts:
            return []
        config = types.EmbedContentConfig(
            task_type=task_type, output_dimensionality=self.dim
        )
        last_error: Exception | None = None
        for attempt in range(self._retries):
            try:
                response = self._client.models.embed_content(
                    model=self.model, contents=texts, config=config
                )
                vectors = [list(e.values or []) for e in (response.embeddings or [])]
                break
            except Exception as exc:  # transient API/network failures
                last_error = exc
                if attempt < self._retries - 1:
                    time.sleep(2**attempt)
        else:
            raise EmbeddingError(f"Embedding failed after {self._retries} attempts: {last_error}")

        if len(vectors) != len(texts):
            raise EmbeddingError(f"Embedding count mismatch: {len(vectors)} != {len(texts)}")
        for vector in vectors:
            if len(vector) != self.dim:
                raise EmbeddingError(f"Embedding dimension mismatch: {len(vector)} != {self.dim}")
        return vectors

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._embed(texts, "RETRIEVAL_DOCUMENT")

    def embed_query(self, text: str) -> list[float]:
        return self._embed([text], "RETRIEVAL_QUERY")[0]


def get_embedding_provider() -> EmbeddingProvider:
    return GeminiEmbeddingProvider()
