from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel


class DistributionItem(BaseModel):
    name: str
    value: int


class WorkloadItem(BaseModel):
    id: UUID | None
    name: str
    count: int


class TrendItem(BaseModel):
    date: str
    created: int
    resolved: int
    volume: int


class ActivityItem(BaseModel):
    id: UUID
    ticket_id: UUID
    ticket_number: str
    subject: str
    event_type: str
    created_at: datetime


class SLAWatchItem(BaseModel):
    id: UUID
    ticket_number: str
    subject: str
    priority: str
    sla_due_at: datetime
    breached: bool


class SupportOverviewResponse(BaseModel):
    scope: Literal["workspace", "personal"]
    days: int
    timezone: Literal["UTC"]
    period_start: datetime
    period_end: datetime
    total_tickets: int
    open_tickets: int
    resolved_tickets: int
    unassigned_tickets: int
    current_sla_breaches: int
    sla_due_soon: int
    sla_eligible_resolutions: int
    sla_met_resolutions: int
    sla_compliance_percent: float | None
    avg_resolution_time_hours: float | None
    avg_first_response_minutes: float | None
    first_response_sample_size: int
    ai_assisted_resolutions: int
    ai_assisted_resolution_rate_percent: float | None
    csat_score: float | None
    csat_sample_size: int
    trends: list[TrendItem]
    priority_distribution: list[DistributionItem]
    category_distribution: list[DistributionItem]
    team_workload: list[WorkloadItem]
    agent_workload: list[WorkloadItem]
    recent_activity: list[ActivityItem]
    sla_watchlist: list[SLAWatchItem]
