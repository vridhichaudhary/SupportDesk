import csv
import io
import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from src.core.dependencies import get_current_user
from src.main import app
from src.models import (
    ActionType,
    AISuggestion,
    AuditLog,
    Customer,
    RoutingDecision,
    SuggestionStatus,
    ThreadType,
    Ticket,
    TicketStatus,
    TicketThread,
    TicketTimeline,
    User,
    UserRole,
)
from src.services.analytics import KPIEngine, analytics_service
from tests.test_ticket_copilot import _setup_org_and_agent


@pytest.fixture
def analytics_fixture(db_session):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    org, agent = _setup_org_and_agent(db_session)
    other_org, other_agent = _setup_org_and_agent(
        db_session, "Other", "analytics-other@example.com"
    )
    customer = Customer(organization_id=org.id, name="Local", email="customer@example.com")
    foreign_customer = Customer(
        organization_id=other_org.id, name="Foreign", email="foreign@example.com"
    )
    customer_user = User(
        organization_id=org.id,
        email="portal@example.com",
        password_hash="unused",
        first_name="Portal",
        last_name="User",
        role=UserRole.CUSTOMER,
        is_active=True,
    )
    db_session.add_all([customer, foreign_customer, customer_user])
    db_session.flush()

    def ticket(name, **values):
        entry = Ticket(
            organization_id=org.id,
            customer_id=customer.id,
            subject=name,
            body=name,
            ticket_number=uuid.uuid4().hex,
            created_at=now - timedelta(days=1),
            status=TicketStatus.OPEN,
        )
        for key, value in values.items():
            setattr(entry, key, value)
        db_session.add(entry)
        db_session.flush()
        return entry

    older = ticket(
        "Old pending",
        created_at=now - timedelta(days=50),
        status=TicketStatus.PENDING_INTERNAL,
        sla_due_at=now - timedelta(hours=1),
    )
    active = ticket("Current open", assigned_user_id=agent.id, sla_due_at=now + timedelta(hours=2))
    resolved = ticket(
        "On-time resolution",
        assigned_user_id=agent.id,
        created_at=now - timedelta(days=3),
        resolved_at=now - timedelta(days=2),
        sla_due_at=now - timedelta(days=2) + timedelta(hours=1),
        status=TicketStatus.RESOLVED,
    )
    late = ticket(
        "Late closed",
        created_at=now - timedelta(days=6),
        resolved_at=now - timedelta(days=1),
        sla_due_at=now - timedelta(days=1, hours=1),
        status=TicketStatus.CLOSED,
    )
    no_sla = ticket(
        "No SLA",
        created_at=now - timedelta(days=2),
        resolved_at=now - timedelta(hours=1),
        status=TicketStatus.RESOLVED,
    )
    ticket("Deleted", deleted_at=now)
    ticket("Merged", merged_into_id=resolved.id)
    ticket("Future", created_at=now + timedelta(days=1))
    ticket(
        "Foreign",
        organization_id=other_org.id,
        customer_id=foreign_customer.id,
        assigned_user_id=other_agent.id,
    )
    for index in range(2):
        suggestion = AISuggestion(
            ticket_id=resolved.id,
            suggested_reply=f"Draft {index}",
            status=SuggestionStatus.ACCEPTED,
            created_at=resolved.created_at,
        )
        db_session.add(suggestion)
        db_session.flush()
        db_session.add(
            AuditLog(
                organization_id=org.id,
                actor_id=agent.id,
                entity_type="AISuggestion",
                entity_id=suggestion.id,
                action_type=ActionType.UPDATE,
                changes_json={"event": "COPILOT_DRAFT_ACTION", "action": "accept"},
                created_at=resolved.resolved_at - timedelta(minutes=1),
            )
        )
    suggestion = AISuggestion(
        ticket_id=no_sla.id,
        suggested_reply="Reviewed after resolution",
        status=SuggestionStatus.ACCEPTED,
        created_at=no_sla.created_at,
    )
    db_session.add(suggestion)
    db_session.flush()
    db_session.add(
        AuditLog(
            organization_id=org.id,
            actor_id=agent.id,
            entity_type="AISuggestion",
            entity_id=suggestion.id,
            action_type=ActionType.UPDATE,
            changes_json={"event": "COPILOT_DRAFT_ACTION", "action": "accept"},
            created_at=now,
        )
    )
    db_session.add(
        RoutingDecision(organization_id=org.id, ticket_id=late.id, created_at=late.created_at)
    )
    db_session.add_all(
        [
            TicketThread(
                ticket_id=resolved.id,
                thread_type=ThreadType.INTERNAL_NOTE,
                sender_user_id=agent.id,
                body="Note",
                created_at=resolved.created_at + timedelta(minutes=5),
            ),
            TicketThread(
                ticket_id=resolved.id,
                thread_type=ThreadType.AGENT_REPLY,
                sender_user_id=agent.id,
                body="Public reply",
                created_at=resolved.created_at + timedelta(minutes=30),
            ),
            TicketThread(
                ticket_id=resolved.id,
                thread_type=ThreadType.AGENT_REPLY,
                sender_user_id=agent.id,
                body="Later reply",
                created_at=resolved.created_at + timedelta(minutes=60),
            ),
            TicketThread(
                ticket_id=active.id,
                thread_type=ThreadType.AGENT_REPLY,
                sender_user_id=agent.id,
                body="Public reply",
                created_at=active.created_at + timedelta(minutes=90),
            ),
            TicketThread(
                ticket_id=late.id,
                thread_type=ThreadType.CUSTOMER_REPLY,
                sender_customer_id=customer.id,
                body="Customer",
                created_at=late.created_at + timedelta(minutes=1),
            ),
            TicketTimeline(
                ticket_id=active.id, event_type="TICKET_CREATED", created_at=active.created_at
            ),
            TicketTimeline(
                ticket_id=older.id, event_type="STATUS_CHANGED", created_at=now - timedelta(hours=1)
            ),
        ]
    )
    db_session.commit()
    return org, agent, customer_user, now


def test_overview_uses_real_cohorts_and_no_placeholder_metrics(db_session, analytics_fixture):
    org, _, _, now = analytics_fixture
    data = analytics_service.overview(db_session, org.id, days=7, now=now)
    assert data["total_tickets"] == 4
    assert (
        data["open_tickets"] == 2
    )  # Includes an older pending ticket, excludes future/deleted/merged.
    assert data["resolved_tickets"] == 3  # Closed tickets retain their measured resolution.
    assert data["unassigned_tickets"] == 1
    assert data["current_sla_breaches"] == 1
    assert data["sla_due_soon"] == 1
    assert data["sla_eligible_resolutions"] == 2
    assert data["sla_compliance_percent"] == 50
    assert (
        data["ai_assisted_resolutions"] == 1
    )  # Duplicate drafts count once; routing and late review do not count.
    assert data["ai_assisted_resolution_rate_percent"] == 33.33
    assert data["avg_first_response_minutes"] == 60
    assert data["first_response_sample_size"] == 2
    assert data["csat_score"] is None
    assert data["csat_sample_size"] == 0
    assert len(data["trends"]) == 7
    assert sum(row["created"] for row in data["trends"]) == 4
    assert sum(row["resolved"] for row in data["trends"]) == 3
    assert sum(row["value"] for row in data["priority_distribution"]) == 4
    assert sum(row["count"] for row in data["agent_workload"]) == 2
    assert len(data["recent_activity"]) == 2


def test_personal_metrics_cannot_include_colleague_or_foreign_work(db_session, analytics_fixture):
    org, agent, _, now = analytics_fixture
    data = analytics_service.overview(db_session, org.id, 7, agent.id, now)
    assert data["scope"] == "personal"
    assert data["total_tickets"] == 2
    assert data["open_tickets"] == 1
    assert data["resolved_tickets"] == 1
    assert data["unassigned_tickets"] == 0
    assert len(data["recent_activity"]) == 1


def test_empty_organization_reports_unknown_rates_not_perfect_scores(db_session):
    org, _ = _setup_org_and_agent(db_session)
    data = analytics_service.overview(db_session, org.id, 7)
    assert data["total_tickets"] == 0
    for field in (
        "sla_compliance_percent",
        "avg_first_response_minutes",
        "avg_resolution_time_hours",
        "ai_assisted_resolution_rate_percent",
        "csat_score",
    ):
        assert data[field] is None
    assert len(data["trends"]) == 7
    assert all(row["created"] == row["resolved"] == 0 for row in data["trends"])


def test_api_enforces_analytics_scope_filters_and_csv_parity(client, db_session, analytics_fixture):
    _, agent, customer, _ = analytics_fixture
    app.dependency_overrides[get_current_user] = lambda: agent
    data = client.get("/api/v1/analytics/overview?days=7").json()
    assert data["scope"] == "personal"
    assert data["total_tickets"] == 2
    export = client.get("/api/v1/analytics/export?type=overview&days=7")
    assert export.status_code == 200
    csv_data = dict(list(csv.reader(io.StringIO(export.text)))[1:])
    assert int(csv_data["total_tickets"]) == data["total_tickets"]
    assert len(json.loads(csv_data["trends"])) == 7
    assert client.get("/api/v1/analytics/export?type=executive&days=7").status_code == 403
    for query in ("days=0", "days=366", "days=-1"):
        assert client.get(f"/api/v1/analytics/overview?{query}").status_code == 422
    assert client.get("/api/v1/analytics/export?type=invalid").status_code == 422
    app.dependency_overrides[get_current_user] = lambda: customer
    assert client.get("/api/v1/analytics/overview").status_code == 403
    assert client.get("/api/v1/analytics/trends").status_code == 403
    agent.role = UserRole.OWNER
    db_session.commit()
    app.dependency_overrides[get_current_user] = lambda: agent
    data = client.get("/api/v1/analytics/overview?days=7").json()
    assert data["scope"] == "workspace"
    assert data["total_tickets"] == 4


def test_kpi_calculators_ignore_missing_sla_and_invalid_clock_data():
    now = datetime.now(timezone.utc)
    valid = Ticket(created_at=now - timedelta(hours=2), resolved_at=now, sla_due_at=now)
    no_sla = Ticket(created_at=now - timedelta(hours=4), resolved_at=now)
    invalid = Ticket(created_at=now + timedelta(hours=1), resolved_at=now)
    assert KPIEngine.calculate_sla_compliance([valid, no_sla]) == 100
    assert KPIEngine.calculate_sla_compliance([no_sla]) is None
    assert KPIEngine.calculate_avg_resolution_hours([valid, no_sla, invalid]) == 3


def test_utc_calendar_window_includes_start_and_excludes_previous_instant(db_session):
    org, _ = _setup_org_and_agent(db_session)
    now = datetime(2026, 11, 30, 12, 0)
    start = datetime(2026, 11, 24)
    customer = Customer(organization_id=org.id, email="calendar@example.com", name="Calendar")
    db_session.add(customer)
    db_session.flush()
    for timestamp in (start, start - timedelta(microseconds=1), now + timedelta(microseconds=1)):
        db_session.add(
            Ticket(
                organization_id=org.id,
                customer_id=customer.id,
                ticket_number=uuid.uuid4().hex,
                subject="Boundary",
                body="Boundary",
                created_at=timestamp,
                status=TicketStatus.OPEN,
            )
        )
    db_session.commit()
    data = analytics_service.overview(db_session, org.id, 7, now=now)
    assert data["total_tickets"] == 1
    assert data["open_tickets"] == 2
    assert data["trends"][0]["created"] == 1
    assert data["period_start"] == "2026-11-24T00:00:00Z"


def test_daily_job_handles_unavailable_metrics_and_snapshots_completed_day(db_session):
    from unittest.mock import patch

    from src.models import AnalyticsSnapshot
    from src.workers.analytics_tasks import aggregate_daily_analytics_task

    org, _ = _setup_org_and_agent(db_session)
    db_session.commit()
    with (
        patch("src.workers.analytics_tasks.SessionLocal", return_value=db_session),
        patch.object(db_session, "close"),
    ):
        aggregate_daily_analytics_task()
        aggregate_daily_analytics_task()
    snapshots = (
        db_session.query(AnalyticsSnapshot)
        .filter(AnalyticsSnapshot.organization_id == org.id)
        .all()
    )
    assert len(snapshots) == 1
    snapshot = snapshots[0]
    yesterday = datetime.now(timezone.utc).date() - timedelta(days=1)
    assert snapshot.date.date() == yesterday
    assert snapshot.total_tickets == 0
    assert snapshot.sla_compliance_percent is None
    assert snapshot.avg_first_response_time_minutes is None
    assert snapshot.avg_resolution_time_minutes is None
    assert snapshot.metrics_json["csat_score"] is None
