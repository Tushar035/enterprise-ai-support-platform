
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.session import get_db
from app.models import User
from app.models.ticket_comment import TicketComment
from app.models.ticket_audit_log import TicketAuditLog
from app.schemas.ticket_comment import (
    TicketCommentCreate,
    TicketCommentResponse,
    TicketAuditLogResponse,
)
from app.services.ticket_access import get_accessible_ticket
from app.services.ticket_audit import record_ticket_audit


router = APIRouter()


@router.post(
    "/tickets/{ticket_id}/comments",
    response_model=TicketCommentResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Ticket Comments"],
)
def create_ticket_comment(
    ticket_id: UUID,
    payload: TicketCommentCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Add a comment to an accessible ticket.

    Tenant admin: any ticket in their tenant.
    Assigned agent: assigned tickets only.
    Customer: tickets they created.
    """

    ticket = get_accessible_ticket(
        ticket_id=ticket_id,
        current_user=current_user,
        db=db,
    )

    comment = TicketComment(
        tenant_id=current_user.tenant_id,
        ticket_id=ticket.id,
        user_id=current_user.id,
        message=payload.message.strip(),
    )

    if not comment.message:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Comment message cannot be empty",
        )

    try:
        db.add(comment)

        record_ticket_audit(
            db=db,
            tenant_id=current_user.tenant_id,
            ticket_id=ticket.id,
            actor_id=current_user.id,
            action="comment_created",
            new_value=comment.message,
        )

        db.commit()
        db.refresh(comment)

        return comment

    except Exception:
        db.rollback()
        raise


@router.get(
    "/tickets/{ticket_id}/comments",
    response_model=list[TicketCommentResponse],
    tags=["Ticket Comments"],
)
def list_ticket_comments(
    ticket_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List comments for a ticket the user can access."""

    ticket = get_accessible_ticket(
        ticket_id=ticket_id,
        current_user=current_user,
        db=db,
    )

    comments = (
        db.query(TicketComment)
        .filter(
            TicketComment.tenant_id == current_user.tenant_id,
            TicketComment.ticket_id == ticket.id,
        )
        .order_by(TicketComment.created_at.asc())
        .all()
    )

    return comments


@router.get(
    "/tickets/{ticket_id}/audit-logs",
    response_model=list[TicketAuditLogResponse],
    tags=["Ticket Audit"],
)
def list_ticket_audit_logs(
    ticket_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Read audit history for an accessible ticket.

    Audit history is read-only through this API.
    """

    ticket = get_accessible_ticket(
        ticket_id=ticket_id,
        current_user=current_user,
        db=db,
    )

    audit_logs = (
        db.query(TicketAuditLog)
        .filter(
            TicketAuditLog.tenant_id == current_user.tenant_id,
            TicketAuditLog.ticket_id == ticket.id,
        )
        .order_by(TicketAuditLog.created_at.asc())
        .all()
    )

    return audit_logs
