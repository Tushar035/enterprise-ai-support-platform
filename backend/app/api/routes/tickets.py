
from uuid import UUID

from fastapi import APIRouter, Depends, status, Query, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import select, func

from app.db.session import get_db
from app.models import Ticket, User
from app.core.dependencies import get_current_user
from app.schemas.ticket import (
    TicketCreate,
    TicketResponse,
    TicketAssign,
    TicketUpdate,
    TicketListResponse,
    AutoAssignmentResponse,
)
from app.core.permissions import require_role
from app.core.roles import UserRole
from app.services.ticket_audit import record_ticket_audit
from app.core.ticket_enums import TicketStatus, TicketPriority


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
    response_model=TicketListResponse,
    tags=["Tickets"],
)
def list_tickets(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ticket_status: TicketStatus | None = Query(
    default=None,
    alias="status",
    ),
    priority: TicketPriority | None = Query(
        default=None,
    ),
):
    # Step 1: Start with tenant isolation
    statement = select(Ticket).where(
        Ticket.tenant_id == current_user.tenant_id
    )

    # Step 2: Apply role-based visibility
    if current_user.role == UserRole.TENANT_ADMIN.value:
        pass

    elif current_user.role == UserRole.SUPPORT_AGENT.value:
        statement = statement.where(
            Ticket.assigned_to == current_user.id
        )

    elif current_user.role == UserRole.CUSTOMER.value:
        statement = statement.where(
            Ticket.created_by == current_user.id
        )

    else:
        raise HTTPException(
            status_code=403,
            detail="You do not have permission to view tickets",
        )

    # Step 3: Apply optional filters
    if ticket_status is not None:
        statement = statement.where(
        Ticket.status == ticket_status.value
    )

    if priority is not None:
        statement = statement.where(
            Ticket.priority == priority.value
        )

    # Step 4: Calculate total matching tickets
    count_statement = select(func.count()).select_from(
        statement.order_by(None).subquery()
    )

    total = db.scalar(count_statement) or 0

    # Step 5: Calculate total pages
    total_pages = (total + page_size - 1) // page_size

    # Step 6: Apply ordering and pagination
    skip = (page - 1) * page_size

    statement = statement.order_by(
        Ticket.created_at.desc(),
        Ticket.id.desc(),
    ).offset(skip).limit(page_size)

    tickets = db.scalars(statement).all()

    # Step 7: Return structured response
    return {
        "items": tickets,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
    }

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



@router.post(
    "/tickets/{ticket_id}/auto-assign",
    response_model=AutoAssignmentResponse,
    tags=["Tickets"],
)
def auto_assign_ticket(
    ticket_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_role(UserRole.TENANT_ADMIN)
    ),
):
    try:
        # Step 1: Lock the ticket inside the administrator's tenant.
        ticket = db.scalar(
            select(Ticket)
            .where(
                Ticket.id == ticket_id,
                Ticket.tenant_id == current_user.tenant_id,
            )
            .with_for_update()
        )

        if ticket is None:
            raise HTTPException(
                status_code=404,
                detail="Ticket not found",
            )

        # Step 2: Find and lock active support agents
        # belonging to this tenant.
        agents = db.scalars(
            select(User)
            .where(
                User.tenant_id == current_user.tenant_id,
                User.role == UserRole.SUPPORT_AGENT.value,
                User.is_active.is_(True),
            )
            .order_by(User.id)
            .with_for_update()
        ).all()

        if not agents:
            raise HTTPException(
                status_code=409,
                detail="No active support agents available",
            )

        # Step 3: Calculate each agent's active workload.
        workload_rows = db.execute(
            select(
                Ticket.assigned_to,
                func.count(Ticket.id).label("active_workload"),
            )
            .where(
                Ticket.tenant_id == current_user.tenant_id,
                Ticket.assigned_to.in_(
                    [agent.id for agent in agents]
                ),
                Ticket.status.in_(
                    ["open", "in_progress", "pending"]
                ),
                # Exclude this ticket when calculating workload.
                Ticket.id != ticket.id,
            )
            .group_by(Ticket.assigned_to)
        ).all()

        workload_by_agent = {
            row.assigned_to: row.active_workload
            for row in workload_rows
        }

        # Step 4: Select the least-loaded agent.
        # UUID provides a deterministic tie-breaker.
        selected_agent = min(
            agents,
            key=lambda agent: (
                workload_by_agent.get(agent.id, 0),
                str(agent.id),
            ),
        )

        active_workload = workload_by_agent.get(
            selected_agent.id,
            0,
        )

        # Step 5: Assign the ticket.
        old_assignee = (
            str(ticket.assigned_to)
            if ticket.assigned_to
            else None
        )

        new_assignee = str(selected_agent.id)

        ticket.assigned_to = selected_agent.id

        # Step 6: Record the assignment in the audit log.
        if old_assignee != new_assignee:
            record_ticket_audit(
                db=db,
                tenant_id=current_user.tenant_id,
                ticket_id=ticket.id,
                actor_id=current_user.id,
                action="ticket_auto_assigned",
                old_value=old_assignee,
                new_value=new_assignee,
            )

        # Step 7: Commit the transaction.
        db.commit()

        return AutoAssignmentResponse(
            ticket_id=ticket.id,
            assigned_to=selected_agent.id,
            agent_name=selected_agent.full_name,
            active_workload=active_workload,
        )

    except Exception:
        db.rollback()
        raise
