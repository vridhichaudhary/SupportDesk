import os
import ssl

import sentry_sdk
from celery import Celery
from celery.schedules import crontab
from sentry_sdk.integrations.celery import CeleryIntegration

from src.core.config import settings

sentry_dsn = os.getenv("SENTRY_DSN")
if sentry_dsn:
    sentry_sdk.init(
        dsn=sentry_dsn,
        environment=os.getenv("ENVIRONMENT", "development"),
        integrations=[CeleryIntegration()],
    )

# Check if we're running tests to avoid starting up a real worker against a broken Redis during CI
is_testing = os.getenv("TESTING", "0") == "1"

# Use the same validated configuration as the API, including local .env files.
# Upstash supports database 0; do not silently switch to another logical database.
redis_url = settings.REDIS_URL

# Initialize Celery
celery_app = Celery(
    "supportdesk_pipeline",
    broker=redis_url,
    backend=redis_url,
    include=[
        "src.workers.document_tasks",
        "src.workers.routing_tasks",
        "src.workers.analytics_tasks",
        "src.workers.webhook_tasks",
        "src.workers.kb_tasks",
    ],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=3600,  # 1 hour max processing
    task_default_queue="default",
    task_routes={
        "src.workers.document_tasks.*": {"queue": "document_processing"},
        "src.workers.kb_tasks.*": {"queue": "document_processing"},
        "src.workers.routing_tasks.*": {"queue": "routing"},
        "src.workers.analytics_tasks.*": {"queue": "analytics"},
        "src.workers.webhook_tasks.*": {"queue": "webhooks"},
    },
    beat_schedule={
        "check-sla-breaches-every-15-mins": {
            "task": "src.workers.routing_tasks.check_sla_breaches_task",
            "schedule": crontab(minute="*/15"),
        },
        "aggregate-daily-analytics-midnight": {
            "task": "src.workers.analytics_tasks.aggregate_daily_analytics_task",
            "schedule": crontab(hour=0, minute=0),
        },
    },
)

if redis_url.startswith("rediss://"):
    # Celery requires explicit SSL configuration for both Redis transports.
    celery_app.conf.update(
        broker_use_ssl={"ssl_cert_reqs": ssl.CERT_REQUIRED},
        redis_backend_use_ssl={"ssl_cert_reqs": ssl.CERT_REQUIRED},
    )

if is_testing:
    celery_app.conf.update(
        task_always_eager=True,
        task_eager_propagates=True,
    )
