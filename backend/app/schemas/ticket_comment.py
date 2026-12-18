
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict


class TicketCommentCreate(BaseModel):
    message: str = Field(min_length=1, max_length=10000)


class TicketCommentResponse(BaseModel):
    id: UUID
    tenant_id: UUID
    ticket_id: UUID
    user_id: UUID
    message: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TicketAuditLogResponse(BaseModel):
    id: UUID
    tenant_id: UUID
    ticket_id: UUID
    actor_id: UUID
    action: str
    old_value: str | None
    new_value: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
