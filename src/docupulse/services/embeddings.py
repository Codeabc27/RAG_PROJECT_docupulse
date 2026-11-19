import asyncio
import logging
from typing import Any, Protocol

from google import genai
from google.genai import errors

from docupulse.core.config import Settings
from docupulse.core.exceptions import AIServiceError, AIServiceTimeoutError

logger = logging.getLogger("docupulse.embeddings")
_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


class EmbeddingProvider(Protocol):
    """Port for generating dense vector embeddings."""

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Generate an embedding vector for each text in `texts`."""
        ...

    async def embed_query(self, query: str) -> list[float]:
        """Generate an embedding vector for a search query."""
        ...


class GeminiEmbeddingService:
    """Batch embedding service backed by Google Gemini embeddings."""

    def __init__(self, settings: Settings, client: Any | None = None) -> None:
        self._settings = settings
        self._client = client or genai.Client(
            api_key=settings.gemini_api_key.get_secret_value()
        )

    async def embed_texts(
        self, texts: list[str], batch_size: int = 20, max_retries: int = 2
    ) -> list[list[float]]:
        if not texts:
            return []

        vectors: list[list[float]] = []
        for start in range(0, len(texts), batch_size):
            batch = texts[start : start + batch_size]
            batch_vectors = await self._embed_batch(batch, max_retries=max_retries)
            vectors.extend(batch_vectors)
        return vectors

    async def embed_query(self, query: str) -> list[float]:
        vectors = await self.embed_texts([query])
        return vectors[0] if vectors else []

    async def _embed_batch(
        self, batch: list[str], max_retries: int
    ) -> list[list[float]]:
        timeout_seconds = self._settings.gemini_timeout_seconds
        for attempt in range(max_retries + 1):
            try:
                response = await asyncio.wait_for(
                    self._client.aio.models.embed_content(
                        model=self._settings.gemini_embedding_model,
                        contents=batch,
                    ),
                    timeout=timeout_seconds,
                )
                embeddings = getattr(response, "embeddings", None) or []
                return [list(getattr(item, "values", [])) for item in embeddings]
            except TimeoutError as exc:
                if attempt == max_retries:
                    raise AIServiceTimeoutError(
                        "Embedding service request timed out."
                    ) from exc
                await asyncio.sleep(1.5 * (2**attempt))
            except errors.APIError as exc:
                if exc.code not in _RETRYABLE_STATUS_CODES or attempt == max_retries:
                    logger.error("Gemini embedding error (code=%s): %s", exc.code, exc.message)
                    raise AIServiceError(
                        f"Upstream embedding service error (status {exc.code})."
                    ) from exc
                await asyncio.sleep(1.5 * (2**attempt))

        raise AIServiceError("Embedding service failed after retries.")
