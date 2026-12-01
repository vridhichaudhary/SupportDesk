import abc
import math
from typing import List, Optional

import google.generativeai as genai
import structlog

from src.core.config import settings
from src.core.exceptions import ServiceUnavailableException
from src.services.ai_observability import observe_ai_call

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
        genai.configure(api_key=self.api_key)

    def get_embedding(
        self, text: str, task_type: str = "retrieval_document"
    ) -> Optional[List[float]]:
        try:
            kwargs = {"model": self.model_name, "content": text, "task_type": task_type}
            # For 768-dim pgvector column compatibility
            if "embedding-001" in self.model_name or "embedding-2" in self.model_name:
                kwargs["output_dimensionality"] = 768
            response = observe_ai_call(
                "knowledge_embedding",
                self.model_name,
                lambda: genai.embed_content(
                    **kwargs, request_options={"timeout": 30, "retry": None}
                ),
                kind="embedding",
            )
            return validate_embedding(response["embedding"])
        except Exception as e:
            logger.error("Gemini embedding generation failed", error_type=type(e).__name__)
            raise ServiceUnavailableException("Knowledge embedding service is unavailable.") from e

    def get_embeddings(
        self, texts: List[str], task_type: str = "retrieval_document"
    ) -> List[Optional[List[float]]]:
        try:
            kwargs = {"model": self.model_name, "content": texts, "task_type": task_type}
            if "embedding-001" in self.model_name or "embedding-2" in self.model_name:
                kwargs["output_dimensionality"] = 768
            response = observe_ai_call(
                "knowledge_embedding_batch",
                self.model_name,
                lambda: genai.embed_content(
                    **kwargs, request_options={"timeout": 30, "retry": None}
                ),
                kind="embedding",
            )
            embeddings = response.get("embedding", [])
            if len(embeddings) != len(texts):
                raise ValueError("Embedding batch size mismatch")
            return [validate_embedding(vector) for vector in embeddings]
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
