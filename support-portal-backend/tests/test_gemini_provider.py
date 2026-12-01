from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from src.core.exceptions import ServiceUnavailableException
from src.services.embeddings import GeminiEmbeddingProvider
from src.services.gemini_provider import GeminiModel, close_gemini_clients, get_gemini_client


def test_clients_are_key_scoped_and_use_developer_api_with_single_attempt():
    close_gemini_clients()
    try:
        with patch(
            "src.services.gemini_provider.genai.Client", side_effect=[MagicMock(), MagicMock()]
        ) as factory:
            first = get_gemini_client("synthetic-key-a")
            assert get_gemini_client("synthetic-key-a") is first
            second = get_gemini_client("synthetic-key-b")
            assert second is not first
            assert factory.call_count == 2
            assert factory.call_args.kwargs["vertexai"] is False
            options = factory.call_args.kwargs["http_options"]
            assert options.timeout == 30000
            assert options.retry_options.attempts == 1
            close_gemini_clients()
            first.close.assert_called_once_with()
            second.close.assert_called_once_with()
    finally:
        close_gemini_clients()


def test_generation_uses_output_cap_without_mutating_prompt():
    client = MagicMock()
    response = SimpleNamespace(text="Synthetic answer", candidates=[])
    client.models.generate_content.return_value = response
    with patch("src.services.gemini_provider.get_gemini_client", return_value=client):
        assert (
            GeminiModel("test-model", "synthetic-key").generate_content("Synthetic prompt")
            is response
        )
    kwargs = client.models.generate_content.call_args.kwargs
    assert kwargs["model"] == "test-model" and kwargs["contents"] == "Synthetic prompt"
    assert kwargs["config"].max_output_tokens == 2048
    client.models.generate_content.assert_called_once()


@pytest.mark.parametrize(
    "text,reason",
    [
        ("Truncated answer", "MAX_TOKENS"),
        ("", "STOP"),
        (None, "SAFETY"),
        ("Partial blocked answer", "SAFETY"),
        ("Partial recitation", "RECITATION"),
    ],
)
def test_incomplete_or_blocked_generation_is_not_presented_as_success(text, reason):
    client = MagicMock()
    client.models.generate_content.return_value = SimpleNamespace(
        text=text, candidates=[SimpleNamespace(finish_reason=reason)]
    )
    with patch("src.services.gemini_provider.get_gemini_client", return_value=client):
        with pytest.raises(ServiceUnavailableException):
            GeminiModel("test-model", "synthetic-key").generate_content("Synthetic prompt")
    client.models.generate_content.assert_called_once()


def test_modern_embedding_config_preserves_batch_order_and_dimensions():
    client = MagicMock()
    client.models.embed_content.return_value = SimpleNamespace(
        embeddings=[SimpleNamespace(values=[0.1] * 768), SimpleNamespace(values=[0.2] * 768)]
    )
    with patch("src.services.embeddings.get_gemini_client", return_value=client):
        vectors = GeminiEmbeddingProvider("synthetic-key").get_embeddings(
            ["First", "Second"], task_type="retrieval_query"
        )
    assert vectors[0][0] == 0.1 and vectors[1][0] == 0.2
    kwargs = client.models.embed_content.call_args.kwargs
    assert kwargs["contents"] == ["First", "Second"]
    assert kwargs["config"].output_dimensionality == 768
    assert kwargs["config"].task_type == "RETRIEVAL_QUERY"


def test_missing_key_never_initializes_a_client():
    with patch("src.services.gemini_provider.genai.Client") as factory:
        with pytest.raises(ServiceUnavailableException):
            get_gemini_client(None)
        factory.assert_not_called()
