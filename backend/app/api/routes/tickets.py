from fastapi import APIRouter, Depends, status, Query, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import select

from app.db.session import get_db
from app.models import Ticket, User
from app.core.dependencies import get_current_user
from app.schemas.ticket import TicketCreate, TicketResponse, TicketAssign, TicketUpdate
from uuid import UUID

from app.core.permissions import require_role
from app.core.roles import UserRole


router = APIRouter()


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

    db.add(new_ticket)
    db.commit()
    db.refresh(new_ticket)

    return new_ticket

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

    # Assign ticket.
    ticket.assigned_to = support_agent.id

    db.commit()
    db.refresh(ticket)

    return ticket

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

    if "status" in updates and updates["status"] is not None:
        ticket.status = updates["status"].value

    if "priority" in updates and updates["priority"] is not None:
        ticket.priority = updates["priority"].value

    db.commit()
    db.refresh(ticket)

    return ticket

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