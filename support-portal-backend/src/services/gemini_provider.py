"""Shared Gemini Developer API clients, with no global SDK configuration."""

from threading import Lock

import structlog
from google import genai
from google.genai import types

from src.core.exceptions import ServiceUnavailableException

logger = structlog.get_logger()
_clients = {}
_lock = Lock()


def get_gemini_client(api_key):
    if not api_key:
        raise ServiceUnavailableException("Gemini is not configured")
    with _lock:
        if api_key not in _clients:
            _clients[api_key] = genai.Client(
                api_key=api_key,
                vertexai=False,
                http_options=types.HttpOptions(
                    timeout=30000, retry_options=types.HttpRetryOptions(attempts=1)
                ),
            )
        return _clients[api_key]


class GeminiModel:
    """Compatibility seam for existing ticket/chat services while the workflow evolves."""

    def __init__(self, model_name, api_key):
        self.model_name = model_name
        self._api_key = api_key

    def generate_content(self, prompt, request_options=None):
        if request_options and request_options != {"timeout": 30, "retry": None}:
            raise ValueError("Generation uses the shared 30-second, single-attempt policy")
        response = get_gemini_client(self._api_key).models.generate_content(
            model=self.model_name,
            contents=prompt,
            config=types.GenerateContentConfig(max_output_tokens=2048, temperature=0.2),
        )
        candidates = response.candidates or []
        if any(
            str(getattr(c.finish_reason, "value", c.finish_reason)) == "MAX_TOKENS"
            for c in candidates
        ):
            raise ServiceUnavailableException(
                "AI response reached the output limit; please retry with a narrower request"
            )
        if any(
            c.finish_reason is not None
            and str(getattr(c.finish_reason, "value", c.finish_reason)) != "STOP"
            for c in candidates
        ):
            raise ServiceUnavailableException("AI did not complete a usable text response")
        if not response.text or not response.text.strip():
            raise ServiceUnavailableException("AI did not return a usable text response")
        return response


def close_gemini_clients():
    with _lock:
        clients = list(_clients.values())
        _clients.clear()
    for client in clients:
        try:
            client.close()
        except Exception as exc:
            logger.warning("Gemini client shutdown failed", error_type=type(exc).__name__)
