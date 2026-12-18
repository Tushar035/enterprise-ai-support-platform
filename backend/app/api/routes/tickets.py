
from uuid import UUID

from fastapi import APIRouter, Depends, status, Query, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import select

from app.db.session import get_db
from app.models import Ticket, User
from app.core.dependencies import get_current_user
from app.schemas.ticket import (
    TicketCreate,
    TicketResponse,
    TicketAssign,
    TicketUpdate,
)
from app.core.permissions import require_role
from app.core.roles import UserRole
from app.services.ticket_audit import record_ticket_audit


router = APIRouter()


# --------------------------------------------------
# CREATE TICKET
# --------------------------------------------------

@router.post(
    "/tickets",
    response_model=TicketResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Tickets"],
)
def create_ticket(
    ticket_data: TicketCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    new_ticket = Ticket(
        tenant_id=current_user.tenant_id,
        created_by=current_user.id,
        title=ticket_data.title,
        description=ticket_data.description,
        status="open",
        priority="medium",
    )

    try:
        db.add(new_ticket)
        db.flush()

        # Record ticket creation in audit history.
        record_ticket_audit(
            db=db,
            tenant_id=current_user.tenant_id,
            ticket_id=new_ticket.id,
            actor_id=current_user.id,
            action="ticket_created",
            new_value="Ticket created",
        )

        db.commit()
        db.refresh(new_ticket)

        return new_ticket

    except Exception:
        db.rollback()
        raise


# --------------------------------------------------
# LIST TICKETS
# --------------------------------------------------

@router.get(
    "/tickets",
    response_model=list[TicketResponse],
    tags=["Tickets"],
)
def list_tickets(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
):
    statement = (
        select(Ticket)
        .where(Ticket.tenant_id == current_user.tenant_id)
        .order_by(Ticket.created_at.desc())
        .offset(skip)
        .limit(limit)
    )

    tickets = db.scalars(statement).all()

    return tickets


# --------------------------------------------------
# ASSIGN TICKET
# --------------------------------------------------

@router.patch(
    "/tickets/{ticket_id}/assign",
    response_model=TicketResponse,
    tags=["Tickets"],
)
def assign_ticket(
    ticket_id: UUID,
    assignment: TicketAssign,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_role(UserRole.TENANT_ADMIN)
    ),
):
    # Find ticket inside administrator's tenant.
    ticket = db.scalar(
        select(Ticket).where(
            Ticket.id == ticket_id,
            Ticket.tenant_id == current_user.tenant_id,
        )
    )

    if ticket is None:
        raise HTTPException(
            status_code=404,
            detail="Ticket not found",
        )

    # Find support agent inside the same tenant.
    support_agent = db.scalar(
        select(User).where(
            User.id == assignment.assigned_to,
            User.tenant_id == current_user.tenant_id,
            User.role == UserRole.SUPPORT_AGENT.value,
            User.is_active.is_(True),
        )
    )

    if support_agent is None:
        raise HTTPException(
            status_code=404,
            detail="Support agent not found",
        )

    old_assignee = (
        str(ticket.assigned_to)
        if ticket.assigned_to
        else None
    )

    new_assignee = str(support_agent.id)

    try:
        ticket.assigned_to = support_agent.id

        if old_assignee != new_assignee:
            record_ticket_audit(
                db=db,
                tenant_id=current_user.tenant_id,
                ticket_id=ticket.id,
                actor_id=current_user.id,
                action="ticket_assigned",
                old_value=old_assignee,
                new_value=new_assignee,
            )

        db.commit()
        db.refresh(ticket)

        return ticket

    except Exception:
        db.rollback()
        raise


# --------------------------------------------------
# UPDATE TICKET STATUS AND PRIORITY
# --------------------------------------------------

@router.patch(
    "/tickets/{ticket_id}",
    response_model=TicketResponse,
    tags=["Tickets"],
)
def update_ticket(
    ticket_id: UUID,
    payload: TicketUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_role(
            UserRole.TENANT_ADMIN,
            UserRole.SUPPORT_AGENT,
        )
    ),
):
    ticket = db.scalar(
        select(Ticket).where(
            Ticket.id == ticket_id,
            Ticket.tenant_id == current_user.tenant_id,
        )
    )

    if ticket is None:
        raise HTTPException(
            status_code=404,
            detail="Ticket not found",
        )

    # Support agents can only update tickets assigned to them.
    if (
        current_user.role == UserRole.SUPPORT_AGENT.value
        and ticket.assigned_to != current_user.id
    ):
        raise HTTPException(
            status_code=403,
            detail="You can only update tickets assigned to you",
        )

    updates = payload.model_dump(exclude_unset=True)

    if not updates:
        raise HTTPException(
            status_code=400,
            detail="No update fields provided",
        )

    old_status = ticket.status
    old_priority = ticket.priority

    try:
        if "status" in updates and updates["status"] is not None:
            ticket.status = updates["status"].value

        if "priority" in updates and updates["priority"] is not None:
            ticket.priority = updates["priority"].value

        # Record status changes.
        if old_status != ticket.status:
            record_ticket_audit(
                db=db,
                tenant_id=current_user.tenant_id,
                ticket_id=ticket.id,
                actor_id=current_user.id,
                action="ticket_status_updated",
                old_value=old_status,
                new_value=ticket.status,
            )

        # Record priority changes.
        if old_priority != ticket.priority:
            record_ticket_audit(
                db=db,
                tenant_id=current_user.tenant_id,
                ticket_id=ticket.id,
                actor_id=current_user.id,
                action="ticket_priority_updated",
                old_value=old_priority,
                new_value=ticket.priority,
            )

        db.commit()
        db.refresh(ticket)

        return ticket

    except Exception:
        db.rollback()
        raise


# --------------------------------------------------
# GET SINGLE TICKET
# --------------------------------------------------

@router.get(
    "/tickets/{ticket_id}",
    response_model=TicketResponse,
    tags=["Tickets"],
)
def get_ticket(
    ticket_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ticket = db.scalar(
        select(Ticket).where(
            Ticket.id == ticket_id,
            Ticket.tenant_id == current_user.tenant_id,
        )
    )

    if ticket is None:
        raise HTTPException(
            status_code=404,
            detail="Ticket not found",
        )

    # Tenant administrator can access all tenant tickets.
    if current_user.role == UserRole.TENANT_ADMIN.value:
        return ticket

    # Support agents can access only assigned tickets.
    if current_user.role == UserRole.SUPPORT_AGENT.value:
        if ticket.assigned_to != current_user.id:
            raise HTTPException(
                status_code=404,
                detail="Ticket not found",
            )

        return ticket

    # Customers can access only tickets they created.
    if current_user.role == UserRole.CUSTOMER.value:
        if ticket.created_by != current_user.id:
            raise HTTPException(
                status_code=404,
                detail="Ticket not found",
            )

        return ticket

    raise HTTPException(
        status_code=403,
        detail="You do not have permission to view this ticket",
    )
