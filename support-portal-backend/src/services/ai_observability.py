"""Optional, metadata-only AI tracing. Never pass customer content to telemetry."""

import hashlib
import hmac
from functools import lru_cache
from typing import Callable, Literal, TypeVar

import structlog

from src.core.config import settings

logger = structlog.get_logger()
T = TypeVar("T")


@lru_cache(maxsize=1)
def get_tracing_client():
    if not (
        settings.LANGFUSE_ENABLED and settings.LANGFUSE_PUBLIC_KEY and settings.LANGFUSE_SECRET_KEY
    ):
        return None
    try:
        from langfuse import Langfuse
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.sampling import TraceIdRatioBased

        return Langfuse(
            public_key=settings.LANGFUSE_PUBLIC_KEY,
            secret_key=settings.LANGFUSE_SECRET_KEY,
            base_url=settings.LANGFUSE_BASE_URL,
            environment=settings.ENVIRONMENT,
            sample_rate=settings.LANGFUSE_SAMPLE_RATE,
            timeout=3,
            flush_at=20,
            flush_interval=5,
            # Isolate this exporter from automatic HTTP/SQL/LLM instrumentation.
            tracer_provider=TracerProvider(
                sampler=TraceIdRatioBased(settings.LANGFUSE_SAMPLE_RATE)
            ),
        )
    except Exception as exc:
        logger.warning("AI tracing initialization failed", error_type=type(exc).__name__)
        return None


def _usage(response) -> dict[str, int]:
    metadata = getattr(response, "usage_metadata", None)
    usage = {}
    for field, key in (("prompt_token_count", "input"), ("total_token_count", "total")):
        count = getattr(metadata, field, None)
        if isinstance(count, int) and not isinstance(count, bool) and count >= 0:
            usage[key] = count
    # Total minus input includes any model reasoning tokens, unlike candidates alone.
    if "total" in usage and "input" in usage and usage["total"] >= usage["input"]:
        usage["output"] = usage["total"] - usage["input"]
    return usage


def observe_ai_call(
    operation: str,
    model: str,
    call: Callable[[], T],
    *,
    organization_id=None,
    kind: Literal["generation", "embedding"] = "generation",
) -> T:
    observation = None
    try:
        client = get_tracing_client()
        if client:
            metadata = {"provider": "gemini", "content_capture": False}
            if organization_id is not None:
                metadata["tenant_ref"] = hmac.new(
                    settings.SECRET_KEY.encode(), str(organization_id).encode(), hashlib.sha256
                ).hexdigest()[:24]
            observation = client.start_observation(
                name=operation, as_type=kind, model=model, metadata=metadata
            )
    except Exception as exc:
        logger.warning("AI trace start failed", error_type=type(exc).__name__)

    # Do not place provider exceptions inside an SDK context manager, which could
    # automatically record exception messages containing prompts or credentials.
    try:
        response = call()
    except Exception as exc:
        if observation:
            try:
                observation.update(level="ERROR", status_message=type(exc).__name__)
            except Exception:
                pass
        raise
    else:
        if observation:
            try:
                observation.update(usage_details=_usage(response))
            except Exception:
                pass
        return response
    finally:
        if observation:
            try:
                observation.end()
            except Exception:
                pass


def shutdown_observability() -> None:
    # Do not create an exporter just because an otherwise idle process is exiting.
    if not get_tracing_client.cache_info().currsize:
        return
    try:
        client = get_tracing_client()
        if client:
            client.shutdown()
    except Exception as exc:
        logger.warning("AI tracing shutdown failed", error_type=type(exc).__name__)
