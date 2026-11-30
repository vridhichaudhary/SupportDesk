from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from src.core.config import settings
from src.services import ai_observability as tracing


def test_trace_records_usage_without_customer_content(monkeypatch):
    client = MagicMock()
    observation = client.start_observation.return_value
    monkeypatch.setattr(tracing, "get_tracing_client", lambda: client)
    response = SimpleNamespace(
        text="private generated answer",
        usage_metadata=SimpleNamespace(prompt_token_count=10, total_token_count=35),
    )
    call = MagicMock(return_value=response)
    assert (
        tracing.observe_ai_call(
            "ticket_draft", "test-model", call, organization_id="private-tenant-id"
        )
        is response
    )
    call.assert_called_once_with()
    observation.update.assert_called_once_with(
        usage_details={"input": 10, "output": 25, "total": 35}
    )
    exported = str(client.mock_calls)
    assert "private generated answer" not in exported
    assert "private-tenant-id" not in exported
    assert "input=" not in exported and "output=" not in exported
    observation.end.assert_called_once_with()


def test_provider_failure_is_preserved_without_exporting_error_message(monkeypatch):
    client = MagicMock()
    monkeypatch.setattr(tracing, "get_tracing_client", lambda: client)
    error = ValueError("private prompt and secret API key")
    with pytest.raises(ValueError) as caught:
        tracing.observe_ai_call("ticket_draft", "test-model", MagicMock(side_effect=error))
    assert caught.value is error
    client.start_observation.return_value.update.assert_called_once_with(
        level="ERROR", status_message="ValueError"
    )
    assert "private prompt" not in str(client.mock_calls)
    client.start_observation.return_value.end.assert_called_once_with()


@pytest.mark.parametrize("failure", ["initialize", "start", "update", "end"])
def test_telemetry_failure_never_retries_or_breaks_ai_call(monkeypatch, failure):
    client = MagicMock()
    if failure == "initialize":
        monkeypatch.setattr(tracing, "get_tracing_client", MagicMock(side_effect=OSError()))
    else:
        monkeypatch.setattr(tracing, "get_tracing_client", lambda: client)
        target = (
            client.start_observation
            if failure == "start"
            else getattr(client.start_observation.return_value, failure)
        )
        target.side_effect = OSError()
    call = MagicMock(return_value=SimpleNamespace())
    assert tracing.observe_ai_call("ticket_draft", "test-model", call) is call.return_value
    call.assert_called_once_with()


def test_missing_configuration_does_not_initialize_exporter(monkeypatch):
    tracing.get_tracing_client.cache_clear()
    monkeypatch.setattr(settings, "LANGFUSE_ENABLED", False)
    try:
        with patch("langfuse.Langfuse") as sdk:
            assert tracing.get_tracing_client() is None
            sdk.assert_not_called()
    finally:
        tracing.get_tracing_client.cache_clear()


def test_sampling_applies_to_the_isolated_provider(monkeypatch):
    tracing.get_tracing_client.cache_clear()
    monkeypatch.setattr(settings, "LANGFUSE_ENABLED", True)
    monkeypatch.setattr(settings, "LANGFUSE_PUBLIC_KEY", "synthetic-public")
    monkeypatch.setattr(settings, "LANGFUSE_SECRET_KEY", "synthetic-secret")
    monkeypatch.setattr(settings, "LANGFUSE_SAMPLE_RATE", 0)
    try:
        with patch("langfuse.Langfuse") as sdk:
            tracing.get_tracing_client()
            provider = sdk.call_args.kwargs["tracer_provider"]
            decision = provider.sampler.should_sample(None, 1234, "synthetic")
            assert not decision.decision.is_sampled()
            provider.shutdown()
    finally:
        tracing.get_tracing_client.cache_clear()


@pytest.mark.parametrize("failure", [True, False])
def test_classifier_logs_do_not_capture_provider_content(failure):
    from src.services.routing_engine import RoutingEngine

    engine = RoutingEngine()
    engine.model = MagicMock()
    if failure:
        engine.model.generate_content.side_effect = ValueError("private-provider-content")
    else:
        engine.model.generate_content.return_value.text = (
            '{"category":"private-provider-content", "priority":"private-provider-content"}'
        )
    with patch("src.services.routing_engine.logger") as logger:
        engine.classify_ticket("private subject", "private body")
        assert "private-provider-content" not in str(logger.mock_calls)
    assert engine.model.generate_content.call_args.kwargs["request_options"] == {
        "timeout": 30,
        "retry": None,
    }
