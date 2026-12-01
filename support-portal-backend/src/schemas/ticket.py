import uuid
from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.models import TicketCategory, TicketPriority, TicketSource, TicketStatus
from src.schemas.customer import CustomerResponse
from src.schemas.thread import ThreadResponse


class TicketBase(BaseModel):
    subject: str = Field(min_length=1, max_length=255)
    body: str = Field(min_length=1, max_length=50000)
    priority: TicketPriority = TicketPriority.MEDIUM
    category: TicketCategory = TicketCategory.GENERAL
    source: TicketSource = TicketSource.WEB
    department_id: Optional[uuid.UUID] = None
    assigned_user_id: Optional[uuid.UUID] = None
    assigned_team_id: Optional[uuid.UUID] = None

    @field_validator("subject", "body")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("Ticket text cannot be blank")
        return value.strip()


class TicketCreate(TicketBase):
    customer_id: Optional[uuid.UUID] = None
    created_by_id: Optional[uuid.UUID] = None
    ticket_number: str = Field(default="", max_length=50)


class TicketUpdate(BaseModel):
    subject: Optional[str] = None
    category: Optional[TicketCategory] = None
    priority: Optional[TicketPriority] = None


class TicketAssign(BaseModel):
    assigned_user_id: Optional[uuid.UUID] = None
    assigned_team_id: Optional[uuid.UUID] = None


class TicketStatusUpdate(BaseModel):
    status: TicketStatus


class TicketPriorityUpdate(BaseModel):
    priority: TicketPriority


class TicketAssigneeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    display_name: Optional[str] = None


class TicketTeamResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str


class TicketResponse(TicketBase):
    id: uuid.UUID
    organization_id: uuid.UUID
    customer_id: uuid.UUID
    ticket_number: str
    status: TicketStatus
    assigned_user: Optional[TicketAssigneeResponse] = None
    assigned_team: Optional[TicketTeamResponse] = None
    customer: Optional[CustomerResponse] = None
    created_by_id: Optional[uuid.UUID] = None
    merged_into_id: Optional[uuid.UUID] = None

    created_at: datetime
    updated_at: datetime
    resolved_at: Optional[datetime] = None
    closed_at: Optional[datetime] = None
    sla_due_at: Optional[datetime] = None

    @field_validator("customer", "assigned_user", "assigned_team", mode="before")
    @classmethod
    def scope_related_record(cls, value, info):
        if value is None or isinstance(value, dict):
            return value
        if getattr(value, "organization_id", None) != info.data.get("organization_id"):
            return None
        if getattr(value, "deleted_at", None) is not None:
            return None
        return value

    class Config:
        from_attributes = True


class TicketDetailResponse(TicketResponse):
    customer: Optional[CustomerResponse] = None
    threads: List[ThreadResponse] = []


class TicketReplyRequest(BaseModel):
    body: str = Field(min_length=1, max_length=50000)
    is_internal: bool = False

    @field_validator("body")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("Reply cannot be blank")
        return value.strip()


class TicketMergeRequest(BaseModel):
    target_ticket_id: uuid.UUID


class BulkActionRequest(BaseModel):
    ticket_ids: List[uuid.UUID] = Field(min_length=1, max_length=100)


class BulkAssignRequest(BulkActionRequest):
    assigned_user_id: Optional[uuid.UUID] = None
    assigned_team_id: Optional[uuid.UUID] = None

    @model_validator(mode="after")
    def assignment_is_explicit(self):
        if not {"assigned_user_id", "assigned_team_id"}.intersection(self.model_fields_set):
            raise ValueError("Choose an agent/team assignment or explicitly unassign")
        return self


class BulkStatusRequest(BulkActionRequest):
    status: TicketStatus


class TicketCitationItem(BaseModel):
    ref_id: int
    title: str
    source_type: str
    document_id: Optional[uuid.UUID] = None
    kb_article_id: Optional[uuid.UUID] = None
    similarity: float = 0.0


class TicketCopilotDraftResponse(BaseModel):
    suggestion_id: uuid.UUID
    ticket_id: uuid.UUID
    draft_reply: str
    citations: List[TicketCitationItem] = []
    confidence_score: Optional[int] = None  # Heuristic retrieval match score (uncalibrated)
    retrieval_match_score: Optional[int] = None  # Explicit uncalibrated semantic match score
    sources_count: int
    model_name: str
    latency_ms: float
    evidence_found: bool
    outcome: Literal["draft_ready", "escalated", "unavailable"] = "escalated"
    reason: Optional[
        Literal[
            "unconfigured",
            "no_evidence",
            "retrieval_unavailable",
            "provider_unavailable",
            "invalid_response",
            "missing_citations",
            "invalid_citations",
            "model_escalation",
        ]
    ] = None
    citation_validation: Literal["passed", "failed", "not_run"] = "not_run"
    context_truncated: bool = False


class TicketCopilotActionRequest(BaseModel):
    action: str  # accept, edit, reject
    edited_reply: Optional[str] = None
