
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, func, or_
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import Conversation, User, Ticket
from app.core.dependencies import get_current_user
from app.core.roles import UserRole
from app.core.conversation_enums import ConversationStatus, ConversationChannel
from app.schemas.conversation import (
    ConversationCreate,
    ConversationUpdate,
    ConversationResponse,
    ConversationAssignmentUpdate,
    ConversationInboxResponse,
    ConversationStatusUpdate,
    ConversationAuditResponse,
    ConversationTicketUpdate,
)
from app.models.conversation_audit_log import ConversationAuditLog
from app.services.conversation_audit import record_conversation_audit
from app.core.permissions import require_role
from app.services.conversation_lifecycle import (
    validate_conversation_transition,
)

router = APIRouter()


# -----------------------------------------
# CREATE CONVERSATION
# -----------------------------------------

@router.post(
    "/conversations",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Conversations"],
)
def create_conversation(
    payload: ConversationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role != UserRole.CUSTOMER.value:
        raise HTTPException(
            status_code=403,
            detail="Only customers can create conversations",
        )

    conversation = Conversation(
        tenant_id=current_user.tenant_id,
        customer_id=current_user.id,
        subject=payload.subject,
        channel=payload.channel.value,
        status=ConversationStatus.OPEN.value,
    )

    try:
        db.add(conversation)
        db.commit()
        db.refresh(conversation)
        return conversation

    except Exception:
        db.rollback()
        raise


# -----------------------------------------
# LIST CONVERSATIONS
# -----------------------------------------

@router.get(
    "/conversations",
    response_model=list[ConversationResponse],
    tags=["Conversations"],
)
def list_conversations(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    statement = select(Conversation).where(
        Conversation.tenant_id == current_user.tenant_id
    )

    if current_user.role == UserRole.TENANT_ADMIN.value:
        pass

    elif current_user.role == UserRole.SUPPORT_AGENT.value:
        statement = statement.where(
            Conversation.assigned_agent_id == current_user.id
        )

    elif current_user.role == UserRole.CUSTOMER.value:
        statement = statement.where(
            Conversation.customer_id == current_user.id
        )

    else:
        raise HTTPException(
            status_code=403,
            detail="You do not have permission to view conversations",
        )

    statement = statement.order_by(
        Conversation.created_at.desc(),
        Conversation.id.desc(),
    )

    return db.scalars(statement).all()


# -----------------------------------------
# GET CONVERSATION DETAILS
# -----------------------------------------

@router.get(
    "/conversations/{conversation_id}",
    response_model=ConversationResponse,
    tags=["Conversations"],
)
def get_conversation(
    conversation_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conversation = db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.tenant_id == current_user.tenant_id,
        )
    )

    if conversation is None:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found",
        )

    if current_user.role == UserRole.TENANT_ADMIN.value:
        pass

    elif current_user.role == UserRole.SUPPORT_AGENT.value:
        if conversation.assigned_agent_id != current_user.id:
            raise HTTPException(
                status_code=404,
                detail="Conversation not found",
            )

    elif current_user.role == UserRole.CUSTOMER.value:
        if conversation.customer_id != current_user.id:
            raise HTTPException(
                status_code=404,
                detail="Conversation not found",
            )

    else:
        raise HTTPException(
            status_code=403,
            detail="You do not have permission to view this conversation",
        )

    return conversation


# -----------------------------------------
# UPDATE CONVERSATION
# -----------------------------------------

@router.patch(
    "/conversations/{conversation_id}",
    response_model=ConversationResponse,
    tags=["Conversations"],
)
def update_conversation(
    conversation_id: UUID,
    payload: ConversationUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conversation = db.scalar(
        select(Conversation)
        .where(
            Conversation.id == conversation_id,
            Conversation.tenant_id == current_user.tenant_id,
        )
        .with_for_update()
    )

    if conversation is None:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found",
        )

    if current_user.role not in (
        UserRole.TENANT_ADMIN.value,
        UserRole.SUPPORT_AGENT.value,
    ):
        raise HTTPException(
            status_code=403,
            detail="You do not have permission to update conversations",
        )

    # Agents can update only their assigned conversations.
    if current_user.role == UserRole.SUPPORT_AGENT.value:
        if conversation.assigned_agent_id != current_user.id:
            raise HTTPException(
                status_code=404,
                detail="Conversation not found",
            )

        if (
            payload.assigned_agent_id is not None
            or payload.ticket_id is not None
        ):
            raise HTTPException(
                status_code=403,
                detail="Agents cannot change conversation assignment or ticket linkage",
            )

    # Reject empty update requests.
    if not payload.model_fields_set:
        raise HTTPException(
            status_code=422,
            detail="At least one update field is required",
        )

    try:
        # Only tenant admins can assign agents.
        if payload.assigned_agent_id is not None:
            if current_user.role != UserRole.TENANT_ADMIN.value:
                raise HTTPException(
                    status_code=403,
                    detail="Only tenant admins can assign agents",
                )

            agent = db.scalar(
                select(User).where(
                    User.id == payload.assigned_agent_id,
                    User.tenant_id == current_user.tenant_id,
                    User.role == UserRole.SUPPORT_AGENT.value,
                    User.is_active.is_(True),
                )
            )

            if agent is None:
                raise HTTPException(
                    status_code=404,
                    detail="Active support agent not found",
                )

            conversation.assigned_agent_id = agent.id

        # Only tenant admins can link tickets.
        if payload.ticket_id is not None:
            if current_user.role != UserRole.TENANT_ADMIN.value:
                raise HTTPException(
                    status_code=403,
                    detail="Only tenant admins can link tickets",
                )

            ticket = db.scalar(
                select(Ticket).where(
                    Ticket.id == payload.ticket_id,
                    Ticket.tenant_id == current_user.tenant_id,
                )
            )

            if ticket is None:
                raise HTTPException(
                    status_code=404,
                    detail="Ticket not found",
                )

            conversation.ticket_id = ticket.id

        # Update conversation status.
        if payload.status is not None:
            conversation.status = payload.status.value

            if payload.status == ConversationStatus.CLOSED:
                conversation.closed_at = datetime.now(timezone.utc)

            elif conversation.closed_at is not None:
                conversation.closed_at = None

        db.commit()
        db.refresh(conversation)

        return conversation

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise


@router.patch(
    "/{conversation_id}/assignment",
    response_model=ConversationResponse,
    tags=["Conversations"],
)
def update_conversation_assignment(
    conversation_id: UUID,
    payload: ConversationAssignmentUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_role(UserRole.TENANT_ADMIN)
    ),
):
    try:
        # 1. Find and lock the conversation within the admin's tenant.
        conversation = (
            db.query(Conversation)
            .filter(
                Conversation.id == conversation_id,
                Conversation.tenant_id == current_user.tenant_id,
            )
            .with_for_update()
            .first()
        )

        if conversation is None:
            raise HTTPException(
                status_code=404,
                detail="Conversation not found",
            )

        # 2. Capture the previous assignment.
        old_agent_id = conversation.assigned_agent_id
        new_agent_id = payload.assigned_agent_id

        # 3. Validate the new agent, unless unassigning.
        if new_agent_id is not None:
            agent = (
                db.query(User)
                .filter(
                    User.id == new_agent_id,
                    User.tenant_id == current_user.tenant_id,
                    User.role == UserRole.SUPPORT_AGENT.value,
                    User.is_active.is_(True),
                )
                .first()
            )

            if agent is None:
                raise HTTPException(
                    status_code=400,
                    detail="Agent not found, inactive, or not a support agent in this tenant",
                )

        # 4. Avoid unnecessary audit records.
        if old_agent_id == new_agent_id:
            return conversation

        # 5. Update assignment and determine audit action.
        conversation.assigned_agent_id = new_agent_id

        if old_agent_id is None and new_agent_id is not None:
            action = "conversation_assigned"
        elif old_agent_id is not None and new_agent_id is not None:
            action = "conversation_reassigned"
        else:
            action = "conversation_unassigned"

        # 6. Record the assignment change.
        record_conversation_audit(
            db=db,
            tenant_id=current_user.tenant_id,
            conversation_id=conversation.id,
            actor_id=current_user.id,
            action=action,
            old_value=str(old_agent_id) if old_agent_id else None,
            new_value=str(new_agent_id) if new_agent_id else None,
        )

        # 7. Commit both changes in one transaction.
        db.commit()
        db.refresh(conversation)

        return conversation

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to update conversation assignment",
        )



@router.get(
    "/inbox",
    response_model=ConversationInboxResponse,
    tags=["Conversations"],
)
def get_agent_inbox(
    status_filter: ConversationStatus | None = None,
    channel: ConversationChannel | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_role(
            UserRole.TENANT_ADMIN,
            UserRole.SUPPORT_AGENT,
        )
    ),
):
    # Validate pagination.
    if page < 1:
        raise HTTPException(
            status_code=400,
            detail="Page must be greater than zero",
        )

    if page_size < 1 or page_size > 100:
        raise HTTPException(
            status_code=400,
            detail="Page size must be between 1 and 100",
        )

    # Base query: only conversations from the current tenant.
    query = db.query(Conversation).filter(
        Conversation.tenant_id == current_user.tenant_id
    )

    # Agents can see only conversations assigned to themselves.
    # Tenant administrators can see all tenant conversations.
    if current_user.role == UserRole.SUPPORT_AGENT.value:
        query = query.filter(
            Conversation.assigned_agent_id == current_user.id
        )

    # Apply optional status filter.
    if status_filter is not None:
        query = query.filter(
            Conversation.status == status_filter.value
        )

    # Apply optional channel filter.
    if channel is not None:
        query = query.filter(
            Conversation.channel == channel.value
        )

    # Search conversation subjects.
    if search and search.strip():
        query = query.filter(
            Conversation.subject.ilike(
                f"%{search.strip()}%"
            )
        )

    # Calculate total before pagination.
    total = query.count()

    # Retrieve the requested page.
    items = (
        query
        .order_by(
            Conversation.updated_at.desc(),
            Conversation.id.desc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    return ConversationInboxResponse(
        total=total,
        page=page,
        page_size=page_size,
        items=items,
    )


@router.patch(
    "/{conversation_id}/status",
    response_model=ConversationResponse,
    tags=["Conversations"],
)
def update_conversation_status(
    conversation_id: UUID,
    payload: ConversationStatusUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_role(
            UserRole.TENANT_ADMIN,
            UserRole.SUPPORT_AGENT,
        )
    ),
):
    try:
        # 1. Find and lock the conversation in the current tenant.
        conversation = (
            db.query(Conversation)
            .filter(
                Conversation.id == conversation_id,
                Conversation.tenant_id == current_user.tenant_id,
            )
            .with_for_update()
            .first()
        )

        if conversation is None:
            raise HTTPException(
                status_code=404,
                detail="Conversation not found",
            )

        # 2. Agents can update only their assigned conversations.
        if (
            current_user.role == UserRole.SUPPORT_AGENT.value
            and conversation.assigned_agent_id != current_user.id
        ):
            raise HTTPException(
                status_code=404,
                detail="Conversation not found",
            )

        # 3. Validate the requested transition.
        old_status = ConversationStatus(conversation.status)
        new_status = payload.status

        validate_conversation_transition(
            current_status=conversation.status,
            new_status=new_status,
        )

        # 4. No database changes for a no-op transition.
        if old_status == new_status:
            return conversation

        # 5. Update status and closure timestamp.
        conversation.status = new_status.value

        if new_status == ConversationStatus.CLOSED:
            conversation.closed_at = datetime.now(timezone.utc)
        else:
            conversation.closed_at = None

        # 6. Update latest activity.
        conversation.updated_at = datetime.now(timezone.utc)

        # 7. Record lifecycle audit.
        record_conversation_audit(
            db=db,
            tenant_id=current_user.tenant_id,
            conversation_id=conversation.id,
            actor_id=current_user.id,
            action="conversation_status_changed",
            old_value=old_status.value,
            new_value=new_status.value,
        )

        # 8. Save status and audit together.
        db.commit()
        db.refresh(conversation)

        return conversation

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to update conversation status",
        )


@router.get(
    "/{conversation_id}/audit-logs",
    response_model=list[ConversationAuditResponse],
    tags=["Conversations"],
)
def get_conversation_audit_logs(
    conversation_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_role(UserRole.TENANT_ADMIN)
    ),
):
    # Verify that the conversation belongs to this tenant.
    conversation = (
        db.query(Conversation)
        .filter(
            Conversation.id == conversation_id,
            Conversation.tenant_id == current_user.tenant_id,
        )
        .first()
    )

    if conversation is None:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found",
        )

    # Retrieve audit records belonging to this conversation.
    audit_logs = (
        db.query(ConversationAuditLog)
        .filter(
            ConversationAuditLog.tenant_id == current_user.tenant_id,
            ConversationAuditLog.conversation_id == conversation_id,
        )
        .order_by(
            ConversationAuditLog.created_at.asc(),
            ConversationAuditLog.id.asc(),
        )
        .all()
    )

    return audit_logs


@router.patch(
    "/{conversation_id}/ticket",
    response_model=ConversationResponse,
    tags=["Conversations"],
)
def update_conversation_ticket(
    conversation_id: UUID,
    payload: ConversationTicketUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_role(UserRole.TENANT_ADMIN)
    ),
):
    try:
        # 1. Find and lock the conversation.
        conversation = (
            db.query(Conversation)
            .filter(
                Conversation.id == conversation_id,
                Conversation.tenant_id == current_user.tenant_id,
            )
            .with_for_update()
            .first()
        )

        if conversation is None:
            raise HTTPException(
                status_code=404,
                detail="Conversation not found",
            )

        old_ticket_id = conversation.ticket_id
        new_ticket_id = payload.ticket_id

        # 2. Validate the requested ticket, unless unlinking.
        if new_ticket_id is not None:
            ticket = (
                db.query(Ticket)
                .filter(
                    Ticket.id == new_ticket_id,
                    Ticket.tenant_id == current_user.tenant_id,
                )
                .first()
            )

            if ticket is None:
                raise HTTPException(
                    status_code=404,
                    detail="Ticket not found in this tenant",
                )

        # 3. Avoid unnecessary updates and audit records.
        if old_ticket_id == new_ticket_id:
            return conversation

        # 4. Update the conversation.
        conversation.ticket_id = new_ticket_id
        conversation.updated_at = datetime.now(timezone.utc)

        # 5. Determine the audit action.
        if old_ticket_id is None:
            action = "conversation_ticket_linked"
        elif new_ticket_id is None:
            action = "conversation_ticket_unlinked"
        else:
            action = "conversation_ticket_relinked"

        # 6. Record the audit event.
        record_conversation_audit(
            db=db,
            tenant_id=current_user.tenant_id,
            conversation_id=conversation.id,
            actor_id=current_user.id,
            action=action,
            old_value=(
                str(old_ticket_id) if old_ticket_id else None
            ),
            new_value=(
                str(new_ticket_id) if new_ticket_id else None
            ),
        )

        # 7. Commit both changes atomically.
        db.commit()
        db.refresh(conversation)

        return conversation

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to update conversation ticket",
        )
