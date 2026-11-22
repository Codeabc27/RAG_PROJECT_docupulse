import logging
from typing import Any, Protocol

from google import genai

from docupulse.core.config import Settings
from docupulse.services.retry import retry_gemini_call

logger = logging.getLogger("docupulse.embeddings")


class EmbeddingProvider(Protocol):
    """Port (interface) for generating dense vector embeddings.

    WHY: Using a `Protocol` lets tests swap in a fast `FakeEmbeddingService`
    without calling the live Google Gemini API.
    """

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Generate an embedding vector for each text in `texts`."""
        ...

    async def embed_query(self, query: str) -> list[float]:
        """Generate an embedding vector for a single search query."""
        ...


class GeminiEmbeddingService:
    """Batch embedding service backed by Google Gemini (`gemini-embedding-001`).

    WHAT: Converts document chunks and user questions into numeric vectors
    so `ChunkRepository.hybrid_search()` can measure semantic similarity.
    CONNECTION: Instantiated once at startup in `main.py` and injected into
    `DocumentService` and `HybridRetrievalService`.
    """

    def __init__(self, settings: Settings, client: Any | None = None) -> None:
        self._settings = settings
        self._client = client or genai.Client(
            api_key=settings.gemini_api_key.get_secret_value()
        )

    async def embed_texts(
        self, texts: list[str], batch_size: int = 20, max_retries: int = 2
    ) -> list[list[float]]:
        """Embed a list of texts in batches to stay within API payload limits."""
        if not texts:
            return []

        vectors: list[list[float]] = []
        for start in range(0, len(texts), batch_size):
            batch = texts[start : start + batch_size]
            batch_vectors = await self._embed_batch(batch, max_retries=max_retries)
            vectors.extend(batch_vectors)
        return vectors

    async def embed_query(self, query: str) -> list[float]:
        """Embed a single user question for vector similarity search."""
        vectors = await self.embed_texts([query])
        return vectors[0] if vectors else []

    async def _embed_batch(
        self, batch: list[str], max_retries: int
    ) -> list[list[float]]:
        """Send one batch of texts to Gemini with timeout and retry handling."""
        response = await retry_gemini_call(
            lambda: self._client.aio.models.embed_content(
                model=self._settings.gemini_embedding_model,
                contents=batch,
            ),
            timeout_seconds=self._settings.gemini_timeout_seconds,
            max_retries=max_retries,
            logger=logger,
            service_label="Embedding service",
        )
        embeddings = getattr(response, "embeddings", None) or []
        return [list(getattr(item, "values", [])) for item in embeddings]
