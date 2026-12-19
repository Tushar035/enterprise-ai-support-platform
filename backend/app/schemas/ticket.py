from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field
from app.core.ticket_enums import TicketStatus, TicketPriority


class TicketCreate(BaseModel):
    title: str = Field(min_length=5, max_length=200)
    description: str = Field(min_length=10)


class TicketResponse(BaseModel):
    id: UUID
    tenant_id: UUID
    created_by: UUID
    assigned_to: UUID | None
    title: str
    description: str
    status: str
    priority: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}

class TicketAssign(BaseModel):
    assigned_to: UUID

class TicketUpdate(BaseModel):
    status: TicketStatus | None = None
    priority: TicketPriority | None = None  

class TicketListResponse(BaseModel):
    items: list[TicketResponse]
    total: int
    page: int
    page_size: int
    total_pages: int      

class AutoAssignmentResponse(BaseModel):
    ticket_id: UUID
    assigned_to: UUID
    agent_name: str
    active_workload: int    