"""Gemini embeddings. Runs on the server only; the API key never reaches the browser."""

import logging
import time

from app.core.config import settings
from app.services.extraction import ProcessingError
from app.services.gemini import get_gemini_client

logger = logging.getLogger("mychatbot.embeddings")

RETRYABLE_CODES = {429, 500, 502, 503, 504}


def estimate_tokens(text: str) -> int:
    """Rough token count (~4 characters per token). The embedding API does not report usage, so usage
    records for embeddings are flagged `estimated`."""
    return max(1, len(text) // 4)


class EmbeddingService:
    def __init__(self) -> None:
        self._client = None

    @property
    def model(self) -> str:
        return settings.EMBEDDING_MODEL

    @property
    def dim(self) -> int:
        return settings.EMBEDDING_DIM

    def _get_client(self):
        if not settings.GEMINI_API_KEY:
            raise ProcessingError("AI embeddings are not configured on the server (GEMINI_API_KEY is missing).")
        return get_gemini_client()  # shared client (Phase 4)

    def _embed(self, texts: list[str], task_type: str) -> list[list[float]]:
        from google.genai import errors, types

        client = self._get_client()
        config = types.EmbedContentConfig(task_type=task_type, output_dimensionality=self.dim)
        for attempt in range(4):
            try:
                result = client.models.embed_content(model=self.model, contents=texts, config=config)
                vectors = [list(e.values) for e in result.embeddings]
                if len(vectors) != len(texts) or any(len(v) != self.dim for v in vectors):
                    raise ProcessingError("Embedding service returned an unexpected result.")
                return vectors
            except errors.APIError as exc:
                if exc.code in RETRYABLE_CODES and attempt < 3:
                    wait = 2 ** attempt
                    logger.warning("Embedding API error %s, retrying in %ss", exc.code, wait)
                    time.sleep(wait)
                    continue
                logger.error("Embedding API error: %s", exc)
                if exc.code == 429:
                    raise ProcessingError("AI service is busy (rate limit). Please reprocess in a few minutes.")
                raise ProcessingError("AI embedding service failed. Please try again later.")
        raise ProcessingError("AI embedding service failed. Please try again later.")

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        size = max(1, settings.EMBED_BATCH_SIZE)
        for i in range(0, len(texts), size):
            vectors.extend(self._embed(texts[i:i + size], "RETRIEVAL_DOCUMENT"))
        return vectors

    def embed_query(self, text: str) -> list[float]:
        return self._embed([text], "RETRIEVAL_QUERY")[0]


embedding_service = EmbeddingService()
