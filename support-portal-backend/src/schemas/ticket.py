import uuid
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator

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


class TicketResponse(TicketBase):
    id: uuid.UUID
    organization_id: uuid.UUID
    customer_id: uuid.UUID
    ticket_number: str
    status: TicketStatus
    created_by_id: Optional[uuid.UUID] = None
    merged_into_id: Optional[uuid.UUID] = None

    created_at: datetime
    updated_at: datetime
    resolved_at: Optional[datetime] = None
    closed_at: Optional[datetime] = None
    sla_due_at: Optional[datetime] = None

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


class TicketCopilotActionRequest(BaseModel):
    action: str  # accept, edit, reject
    edited_reply: Optional[str] = None
