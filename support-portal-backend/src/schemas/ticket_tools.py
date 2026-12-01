from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from src.models import TicketCategory, TicketPriority, TicketStatus


class TicketFilterValues(BaseModel):
    model_config = ConfigDict(extra="forbid")
    q: str = Field("", max_length=200)
    status: TicketStatus | None = None
    priority: TicketPriority | None = None
    category: TicketCategory | None = None
    mine: bool = False
    unassigned: bool = False
    sla_breached: bool = False
    sort_by: Literal[
        "created_at", "updated_at", "subject", "priority", "status", "ticket_number"
    ] = "created_at"
    sort_order: Literal["asc", "desc"] = "desc"


class SavedFilterCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    filters: TicketFilterValues


class SavedFilterResponse(BaseModel):
    id: UUID
    name: str
    filters_json: TicketFilterValues
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class TicketLinkCreate(BaseModel):
    target_ticket_id: UUID
    link_type: Literal["related", "duplicate"] = "related"


class MentionNoteCreate(BaseModel):
    body: str = Field(min_length=1, max_length=20000)
    user_ids: list[UUID] = Field(min_length=1, max_length=20)
