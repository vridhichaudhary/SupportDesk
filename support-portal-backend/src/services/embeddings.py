import abc
import math
from typing import List, Optional

import structlog
from google.genai import types

from src.core.config import settings
from src.core.exceptions import ServiceUnavailableException
from src.services.ai_observability import observe_ai_call
from src.services.gemini_provider import get_gemini_client

logger = structlog.get_logger()


class EmbeddingProvider(abc.ABC):
    @abc.abstractmethod
    def get_embedding(
        self, text: str, task_type: str = "retrieval_document"
    ) -> Optional[List[float]]:
        pass

    @abc.abstractmethod
    def get_embeddings(
        self, texts: List[str], task_type: str = "retrieval_document"
    ) -> List[Optional[List[float]]]:
        pass


class GeminiEmbeddingProvider(EmbeddingProvider):
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.model_name = settings.GEMINI_EMBEDDING_MODEL

    def _embed(self, texts, task_type, operation):
        return observe_ai_call(
            operation,
            self.model_name,
            lambda: get_gemini_client(self.api_key).models.embed_content(
                model=self.model_name.removeprefix("models/"),
                contents=texts,
                config=types.EmbedContentConfig(
                    task_type=task_type.upper(), output_dimensionality=768
                ),
            ),
            kind="embedding",
        )

    def get_embedding(
        self, text: str, task_type: str = "retrieval_document"
    ) -> Optional[List[float]]:
        try:
            response = self._embed([text], task_type, "knowledge_embedding")
            if not response.embeddings or len(response.embeddings) != 1:
                raise ValueError("Embedding response size mismatch")
            return validate_embedding(response.embeddings[0].values)
        except Exception as e:
            logger.error("Gemini embedding generation failed", error_type=type(e).__name__)
            raise ServiceUnavailableException("Knowledge embedding service is unavailable.") from e

    def get_embeddings(
        self, texts: List[str], task_type: str = "retrieval_document"
    ) -> List[Optional[List[float]]]:
        try:
            if not texts:
                return []
            response = self._embed(texts, task_type, "knowledge_embedding_batch")
            embeddings = response.embeddings or []
            if len(embeddings) != len(texts):
                raise ValueError("Embedding batch size mismatch")
            return [validate_embedding(embedding.values) for embedding in embeddings]
        except Exception as e:
            logger.error(
                "Gemini batch embedding generation failed",
                error_type=type(e).__name__,
                num_texts=len(texts),
            )
            raise ServiceUnavailableException("Knowledge embedding service is unavailable.") from e


def validate_embedding(vector) -> List[float]:
    if not isinstance(vector, (list, tuple)) or len(vector) != 768:
        raise ValueError("Embedding dimension mismatch")
    values = [float(value) for value in vector]
    if not all(math.isfinite(value) for value in values) or not any(values):
        raise ValueError("Invalid embedding values")
    return values


class UnconfiguredEmbeddingProvider(EmbeddingProvider):
    """Missing credentials are an explicit error, never fabricated knowledge."""

    def get_embedding(self, text: str, task_type: str = "retrieval_document"):
        raise ServiceUnavailableException("Knowledge embedding service is not configured.")

    def get_embeddings(self, texts: List[str], task_type: str = "retrieval_document"):
        raise ServiceUnavailableException("Knowledge embedding service is not configured.")


def _init_embedding_service() -> EmbeddingProvider:
    if settings.GEMINI_API_KEY:
        logger.info("Initializing Gemini embedding service")
        return GeminiEmbeddingProvider(api_key=settings.GEMINI_API_KEY)
    else:
        logger.warning("Knowledge embedding service is unconfigured")
        return UnconfiguredEmbeddingProvider()


embedding_service = _init_embedding_service()
