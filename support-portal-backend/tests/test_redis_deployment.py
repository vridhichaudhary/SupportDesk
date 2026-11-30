"""Deployment boundaries for TLS Redis and optional worker probes."""

import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from src.core.config import settings
from src.services.health import health_service


def test_celery_reads_dotenv_and_requires_valid_tls_certificates(tmp_path):
    (tmp_path / ".env").write_text(
        "REDIS_URL=rediss://default:synthetic-password@redis.example.invalid:6379\n"
    )
    env = os.environ.copy()
    env.pop("REDIS_URL", None)
    env["ENVIRONMENT"] = "testing"
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            """
import ssl
from src.core.celery_app import celery_app
from src.core.config import settings
assert settings.REDIS_URL.startswith('rediss://')
assert celery_app.conf.broker_url == settings.REDIS_URL
assert celery_app.conf.result_backend == settings.REDIS_URL
assert celery_app.conf.broker_use_ssl['ssl_cert_reqs'] == ssl.CERT_REQUIRED
assert celery_app.backend.client.connection_pool.connection_kwargs['ssl_cert_reqs'] == ssl.CERT_REQUIRED
""",
        ],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_disabled_worker_probe_never_contacts_broker(monkeypatch):
    monkeypatch.setattr(settings, "CELERY_HEALTH_CHECK_ENABLED", False)
    with patch("src.services.health.celery_app.control.inspect") as inspect:
        assert health_service._ping_celery() == "not_checked"
        inspect.assert_not_called()


@pytest.mark.parametrize("dependency", ["database", "redis", "celery"])
def test_health_failures_do_not_log_connection_secrets(monkeypatch, dependency):
    monkeypatch.setattr(settings, "CELERY_HEALTH_CHECK_ENABLED", True)
    error = ConnectionError("rediss://default:private-password@private-host:6379")
    target = MagicMock()
    target.execute.side_effect = error
    target.ping.side_effect = error
    with (
        patch("src.services.health.logger.warning") as warning,
        patch("src.services.health.celery_app.control.inspect", side_effect=error),
    ):
        if dependency == "celery":
            result = health_service._ping_celery()
        else:
            result = getattr(health_service, f"_ping_{dependency}")(target)
        assert result == "unhealthy"
        assert warning.call_args.kwargs == {"error_type": "ConnectionError"}
        assert "private-password" not in str(warning.call_args)
