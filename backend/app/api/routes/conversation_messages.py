
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import Conversation, ConversationMessage, User
from app.core.dependencies import get_current_user
from app.core.roles import UserRole
from app.schemas.conversation import (
    ConversationMessageCreate,
    ConversationMessageResponse,
)

router = APIRouter()


def get_accessible_conversation(
    conversation_id,
    current_user: User,
    db: Session,
    lock: bool = False,
):
    statement = select(Conversation).where(
        Conversation.id == conversation_id,
        Conversation.tenant_id == current_user.tenant_id,
    )

    # Lock the conversation row when performing a write.
    if lock:
        statement = statement.with_for_update()

    conversation = db.scalar(statement)

    if conversation is None:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found",
        )

    if current_user.role == UserRole.TENANT_ADMIN.value:
        return conversation

    if current_user.role == UserRole.SUPPORT_AGENT.value:
        if conversation.assigned_agent_id != current_user.id:
            raise HTTPException(
                status_code=404,
                detail="Conversation not found",
            )
        return conversation

    if current_user.role == UserRole.CUSTOMER.value:
        if conversation.customer_id != current_user.id:
            raise HTTPException(
                status_code=404,
                detail="Conversation not found",
            )
        return conversation

    raise HTTPException(
        status_code=403,
        detail="You do not have permission to access this conversation",
    )


# -----------------------------------------
# SEND CONVERSATION MESSAGE
# -----------------------------------------

@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=ConversationMessageResponse,
    status_code=201,
    tags=["Conversation Messages"],
)
def send_conversation_message(
    conversation_id: str,
    payload: ConversationMessageCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from uuid import UUID

    conversation = get_accessible_conversation(
        UUID(conversation_id),
        current_user,
        db,
        lock=True,
    )

    if current_user.role == UserRole.TENANT_ADMIN.value:
        raise HTTPException(
            status_code=403,
            detail="Tenant admins cannot send conversation messages",
        )

    if conversation.status == "closed":
        raise HTTPException(
            status_code=409,
            detail="Cannot send messages to a closed conversation",
        )

    message_content = payload.content.strip()

    if not message_content:
        raise HTTPException(
            status_code=422,
            detail="Message content cannot be empty",
        )

    if current_user.role == UserRole.CUSTOMER.value:
        sender_type = "customer"
    else:
        sender_type = "agent"

    message = ConversationMessage(
        tenant_id=current_user.tenant_id,
        conversation_id=conversation.id,
        sender_id=current_user.id,
        sender_type=sender_type,
        content=message_content,
    )

    try:
        db.add(message)
        conversation.updated_at = func.now()

        db.commit()
        db.refresh(message)

        return message

    except Exception:
        db.rollback()
        raise


# -----------------------------------------
# LIST CONVERSATION MESSAGES
# -----------------------------------------

@router.get(
    "/conversations/{conversation_id}/messages",
    response_model=list[ConversationMessageResponse],
    tags=["Conversation Messages"],
)
def list_conversation_messages(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from uuid import UUID

    conversation = get_accessible_conversation(
        UUID(conversation_id),
        current_user,
        db,
    )

    statement = (
        select(ConversationMessage)
        .where(
            ConversationMessage.tenant_id == current_user.tenant_id,
            ConversationMessage.conversation_id == conversation.id,
        )
        .order_by(
            ConversationMessage.created_at.asc(),
            ConversationMessage.id.asc(),
        )
    )

    return db.scalars(statement).all()
