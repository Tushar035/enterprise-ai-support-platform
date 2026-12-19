
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict

from app.core.conversation_enums import (
    ConversationStatus,
    ConversationChannel,
)


# -----------------------------------------
# CREATE CONVERSATION
# -----------------------------------------

class ConversationCreate(BaseModel):
    subject: str = Field(
        min_length=3,
        max_length=200,
    )

    channel: ConversationChannel = ConversationChannel.WEB


# -----------------------------------------
# UPDATE CONVERSATION
# -----------------------------------------

class ConversationUpdate(BaseModel):
    status: ConversationStatus | None = None

    assigned_agent_id: UUID | None = None

    ticket_id: UUID | None = None


# -----------------------------------------
# CONVERSATION RESPONSE
# -----------------------------------------

class ConversationResponse(BaseModel):
    id: UUID
    tenant_id: UUID
    customer_id: UUID
    assigned_agent_id: UUID | None
    ticket_id: UUID | None
    subject: str
    status: ConversationStatus
    channel: ConversationChannel
    created_at: datetime
    updated_at: datetime
    closed_at: datetime | None

    model_config = ConfigDict(from_attributes=True)


# -----------------------------------------
# CREATE CONVERSATION MESSAGE
# -----------------------------------------

class ConversationMessageCreate(BaseModel):
    content: str = Field(
        min_length=1,
        max_length=10000,
    )


# -----------------------------------------
# CONVERSATION MESSAGE RESPONSE
# -----------------------------------------

class ConversationMessageResponse(BaseModel):
    id: UUID
    tenant_id: UUID
    conversation_id: UUID
    sender_id: UUID | None
    sender_type: str
    content: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ConversationAssignmentUpdate(BaseModel):
    assigned_agent_id: UUID | None


class ConversationInboxResponse(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[ConversationResponse]


class ConversationStatusUpdate(BaseModel):
    status: ConversationStatus


class ConversationAuditResponse(BaseModel):
    id: UUID
    tenant_id: UUID
    conversation_id: UUID
    actor_id: UUID
    action: str
    old_value: str | None
    new_value: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ConversationTicketUpdate(BaseModel):
    ticket_id: UUID | None


