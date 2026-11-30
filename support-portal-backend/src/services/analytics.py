"""Tenant-scoped support metrics with explicit UTC cohorts and unavailable values."""

import csv
import io
import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

from sqlalchemy import and_, func
from sqlalchemy.orm import Session

from src.models import (
    AISuggestion,
    AuditLog,
    SuggestionStatus,
    Team,
    ThreadType,
    Ticket,
    TicketStatus,
    TicketThread,
    TicketTimeline,
    User,
    UserRole,
)

ACTIVE_STATUSES = (
    TicketStatus.NEW,
    TicketStatus.OPEN,
    TicketStatus.ASSIGNED,
    TicketStatus.PENDING_CUSTOMER,
    TicketStatus.PENDING_INTERNAL,
    TicketStatus.REOPENED,
)
RESOLVED_STATUSES = (TicketStatus.RESOLVED, TicketStatus.CLOSED)


def utc_naive(value):
    return value.astimezone(timezone.utc).replace(tzinfo=None) if value.tzinfo else value


def ratio(numerator, denominator):
    return round(100 * numerator / denominator, 2) if denominator else None


def hours_between(db, end, start):
    if db.bind.dialect.name == "sqlite":
        return (func.julianday(end) - func.julianday(start)) * 24
    return func.extract("epoch", end - start) / 3600


class AnalyticsService:
    def overview(
        self, db: Session, org_id: uuid.UUID, days: int = 30, agent_id=None, now=None
    ) -> Dict[str, Any]:
        if not 1 <= days <= 365:
            raise ValueError("Analytics days must be between 1 and 365")
        now = utc_naive(now or datetime.now(timezone.utc))
        since = (now - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
        scope = [
            Ticket.organization_id == org_id,
            Ticket.deleted_at.is_(None),
            Ticket.merged_into_id.is_(None),
        ]
        if agent_id is not None:
            scope.append(Ticket.assigned_user_id == agent_id)
        base = db.query(Ticket).filter(*scope)
        created = base.filter(Ticket.created_at >= since, Ticket.created_at <= now)
        resolved = base.filter(
            Ticket.status.in_(RESOLVED_STATUSES),
            Ticket.resolved_at >= since,
            Ticket.resolved_at <= now,
        )
        active = base.filter(Ticket.status.in_(ACTIVE_STATUSES), Ticket.created_at <= now)
        created_count = created.count()
        resolved_count = resolved.count()
        sla_eligible = resolved.filter(Ticket.sla_due_at.is_not(None)).count()
        sla_met = resolved.filter(
            Ticket.sla_due_at.is_not(None), Ticket.resolved_at <= Ticket.sla_due_at
        ).count()
        resolution_hours = (
            resolved.filter(Ticket.resolved_at >= Ticket.created_at)
            .with_entities(func.avg(hours_between(db, Ticket.resolved_at, Ticket.created_at)))
            .scalar()
        )

        # Distinct resolved tickets with an actual review audit before resolution.
        # A routed ticket or merely generated suggestion is not an AI resolution.
        reviewed = (
            db.query(AISuggestion.id)
            .join(AuditLog, AuditLog.entity_id == AISuggestion.id)
            .filter(
                AISuggestion.ticket_id == Ticket.id,
                AISuggestion.status.in_([SuggestionStatus.ACCEPTED, SuggestionStatus.EDITED]),
                AuditLog.organization_id == org_id,
                AuditLog.entity_type == "AISuggestion",
                AuditLog.changes_json["event"].as_string() == "COPILOT_DRAFT_ACTION",
                AuditLog.changes_json["action"].as_string().in_(["accept", "edit"]),
                AuditLog.created_at <= Ticket.resolved_at,
            )
            .exists()
        )
        assisted_count = resolved.filter(reviewed).count()

        # Internal notes, customer replies and system events cannot be first response.
        first_replies = (
            db.query(
                TicketThread.ticket_id.label("ticket_id"),
                func.min(TicketThread.created_at).label("first_at"),
            )
            .join(User, TicketThread.sender_user_id == User.id)
            .filter(
                TicketThread.thread_type == ThreadType.AGENT_REPLY,
                User.organization_id == org_id,
                User.role.in_([UserRole.OWNER, UserRole.ADMIN, UserRole.AGENT]),
                TicketThread.created_at <= now,
            )
            .group_by(TicketThread.ticket_id)
            .subquery()
        )
        first_response_query = created.join(
            first_replies, first_replies.c.ticket_id == Ticket.id
        ).filter(first_replies.c.first_at >= Ticket.created_at)
        first_response_hours, first_response_count = first_response_query.with_entities(
            func.avg(hours_between(db, first_replies.c.first_at, Ticket.created_at)),
            func.count(Ticket.id),
        ).one()

        def distribution(column):
            return [
                {"name": key.value, "value": count}
                for key, count in created.with_entities(column, func.count(Ticket.id))
                .group_by(column)
                .order_by(column)
                .all()
            ]

        # Database aggregation keeps transfers proportional to the bounded day buckets.
        created_days = dict(
            created.with_entities(func.date(Ticket.created_at), func.count(Ticket.id))
            .group_by(func.date(Ticket.created_at))
            .all()
        )
        resolved_days = dict(
            resolved.with_entities(func.date(Ticket.resolved_at), func.count(Ticket.id))
            .group_by(func.date(Ticket.resolved_at))
            .all()
        )
        created_days = {str(key): value for key, value in created_days.items()}
        resolved_days = {str(key): value for key, value in resolved_days.items()}
        trends = []
        for offset in range(days):
            date = (since + timedelta(days=offset)).date().isoformat()
            volume = created_days.get(date, 0)
            trends.append(
                {
                    "date": date,
                    "created": volume,
                    "volume": volume,
                    "resolved": resolved_days.get(date, 0),
                }
            )

        team_workload = (
            active.outerjoin(
                Team, and_(Ticket.assigned_team_id == Team.id, Team.organization_id == org_id)
            )
            .with_entities(Team.id, func.coalesce(Team.name, "Unassigned"), func.count(Ticket.id))
            .group_by(Team.id, Team.name)
            .order_by(func.count(Ticket.id).desc())
            .limit(10)
            .all()
        )
        agent_workload = (
            active.outerjoin(
                User, and_(Ticket.assigned_user_id == User.id, User.organization_id == org_id)
            )
            .with_entities(User.id, User.first_name, User.last_name, func.count(Ticket.id))
            .group_by(User.id, User.first_name, User.last_name)
            .order_by(func.count(Ticket.id).desc())
            .limit(10)
            .all()
        )
        latest = (
            db.query(TicketTimeline, Ticket.ticket_number, Ticket.subject)
            .join(Ticket, Ticket.id == TicketTimeline.ticket_id)
            .filter(*scope, TicketTimeline.created_at >= since, TicketTimeline.created_at <= now)
            .order_by(TicketTimeline.created_at.desc(), TicketTimeline.id.desc())
            .limit(8)
            .all()
        )
        due = (
            active.filter(Ticket.sla_due_at.is_not(None))
            .order_by(Ticket.sla_due_at, Ticket.id)
            .limit(8)
            .all()
        )
        backlog = active.count()
        unassigned = active.filter(Ticket.assigned_user_id.is_(None)).count()
        breached = active.filter(Ticket.sla_due_at < now).count()
        due_soon = active.filter(
            Ticket.sla_due_at >= now, Ticket.sla_due_at <= now + timedelta(hours=4)
        ).count()

        return {
            "scope": "personal" if agent_id else "workspace",
            "days": days,
            "timezone": "UTC",
            "period_start": since.isoformat() + "Z",
            "period_end": now.isoformat() + "Z",
            "total_tickets": created_count,
            "open_tickets": backlog,
            "resolved_tickets": resolved_count,
            "unassigned_tickets": unassigned,
            "current_sla_breaches": breached,
            "sla_due_soon": due_soon,
            "sla_eligible_resolutions": sla_eligible,
            "sla_met_resolutions": sla_met,
            "sla_compliance_percent": ratio(sla_met, sla_eligible),
            "avg_resolution_time_hours": (
                round(float(resolution_hours), 2) if resolution_hours is not None else None
            ),
            "avg_first_response_minutes": (
                round(float(first_response_hours) * 60, 2)
                if first_response_hours is not None
                else None
            ),
            "first_response_sample_size": first_response_count,
            "ai_assisted_resolutions": assisted_count,
            "ai_assisted_resolution_rate_percent": ratio(assisted_count, resolved_count),
            "csat_score": None,
            "csat_sample_size": 0,
            "trends": trends,
            "priority_distribution": distribution(Ticket.priority),
            "category_distribution": distribution(Ticket.category),
            "team_workload": [
                {"id": str(id) if id else None, "name": name, "count": count}
                for id, name, count in team_workload
            ],
            "agent_workload": [
                {
                    "id": str(id) if id else None,
                    "name": f"{first or ''} {last or ''}".strip() or "Unassigned",
                    "count": count,
                }
                for id, first, last, count in agent_workload
            ],
            "recent_activity": [
                {
                    "id": str(event.id),
                    "ticket_id": str(event.ticket_id),
                    "ticket_number": number,
                    "subject": subject,
                    "event_type": event.event_type,
                    "created_at": utc_naive(event.created_at).isoformat() + "Z",
                }
                for event, number, subject in latest
            ],
            "sla_watchlist": [
                {
                    "id": str(ticket.id),
                    "ticket_number": ticket.ticket_number,
                    "subject": ticket.subject,
                    "priority": ticket.priority.value,
                    "sla_due_at": utc_naive(ticket.sla_due_at).isoformat() + "Z",
                    "breached": utc_naive(ticket.sla_due_at) < now,
                }
                for ticket in due
            ],
        }

    def get_executive_dashboard(self, db, org_id, days=30, now=None):
        data = self.overview(db, org_id, days, now=now)
        # Compatibility keys retain corrected definitions; missing metrics stay null.
        return {
            **data,
            "ai_resolution_rate_percent": data["ai_assisted_resolution_rate_percent"],
            "knowledge_usage": None,
        }

    def get_manager_dashboard(self, db, org_id, days=30):
        data = self.overview(db, org_id, days)
        return {
            **data,
            "tickets_by_team": [
                {"team": row["name"], "count": row["count"]} for row in data["team_workload"]
            ],
            "queue_size": data["unassigned_tickets"],
            "agent_utilization_percent": None,
            "escalations": None,
            "routing_accuracy": None,
        }

    def get_agent_dashboard(self, db, org_id, agent_id, days=30):
        data = self.overview(db, org_id, days, agent_id)
        accepted = (
            db.query(AISuggestion.id)
            .join(Ticket, Ticket.id == AISuggestion.ticket_id)
            .filter(
                Ticket.organization_id == org_id,
                Ticket.assigned_user_id == agent_id,
                Ticket.deleted_at.is_(None),
                AISuggestion.status.in_([SuggestionStatus.ACCEPTED, SuggestionStatus.EDITED]),
                AISuggestion.created_at >= datetime.fromisoformat(data["period_start"][:-1]),
                AISuggestion.created_at <= datetime.fromisoformat(data["period_end"][:-1]),
            )
            .count()
        )
        today = datetime.now(timezone.utc).replace(
            hour=0, minute=0, second=0, microsecond=0, tzinfo=None
        )
        resolved_today = (
            db.query(Ticket.id)
            .filter(
                Ticket.organization_id == org_id,
                Ticket.assigned_user_id == agent_id,
                Ticket.deleted_at.is_(None),
                Ticket.merged_into_id.is_(None),
                Ticket.status.in_(RESOLVED_STATUSES),
                Ticket.resolved_at >= today,
                Ticket.resolved_at <= datetime.fromisoformat(data["period_end"][:-1]),
            )
            .count()
        )
        return {
            **data,
            "assigned_tickets": data["total_tickets"],
            "resolved_today": resolved_today,
            "customer_rating": None,
            "ai_suggestions_accepted": accepted,
        }

    def get_trends(self, db, org_id, days=30, agent_id=None):
        return self.overview(db, org_id, days, agent_id)["trends"]

    def export_csv(self, db, org_id, dashboard_type, days=30, agent_id=None):
        data = self.overview(db, org_id, days, agent_id)
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["metric", "value"])
        for key, value in data.items():
            # Flatten structured values without inserting cells controlled by ticket content.
            rendered = (
                json.dumps(value, ensure_ascii=False) if isinstance(value, (list, dict)) else value
            )
            if isinstance(rendered, str) and rendered.startswith(("=", "+", "-", "@", "\t", "\r")):
                rendered = "'" + rendered
            writer.writerow([key, rendered])
        return output.getvalue()


class KPIEngine:
    @staticmethod
    def calculate_sla_compliance(tickets: List[Ticket]):
        eligible = [t for t in tickets if t.sla_due_at and t.resolved_at]
        met = sum(1 for t in eligible if utc_naive(t.resolved_at) <= utc_naive(t.sla_due_at))
        return ratio(met, len(eligible))

    @staticmethod
    def calculate_avg_resolution_hours(tickets: List[Ticket]):
        durations = [
            (utc_naive(t.resolved_at) - utc_naive(t.created_at)).total_seconds() / 3600
            for t in tickets
            if t.resolved_at
            and t.created_at
            and utc_naive(t.resolved_at) >= utc_naive(t.created_at)
        ]
        return round(sum(durations) / len(durations), 2) if durations else None


analytics_service = AnalyticsService()
