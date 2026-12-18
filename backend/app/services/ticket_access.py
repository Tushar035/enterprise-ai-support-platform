
from fastapi import HTTPException, status

from app.core.roles import UserRole
from app.models import Ticket, User


def get_accessible_ticket(
    ticket_id,
    current_user: User,
    db,
) -> Ticket:
    """
    Return a ticket only if the authenticated user
    is allowed to access it.

    Tenant admins: all tickets in their tenant.
    Support agents: tickets assigned to them.
    Customers: tickets created by them.
    """

    ticket = (
        db.query(Ticket)
        .filter(
            Ticket.id == ticket_id,
            Ticket.tenant_id == current_user.tenant_id,
        )
        .first()
    )

    # Return 404 instead of revealing whether a ticket
    # exists in another tenant.
    if ticket is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ticket not found",
        )

    if current_user.role == UserRole.TENANT_ADMIN.value:
        return ticket

    if current_user.role == UserRole.SUPPORT_AGENT.value:
        if ticket.assigned_to == current_user.id:
            return ticket

    if current_user.role == UserRole.CUSTOMER.value:
        if ticket.created_by == current_user.id:
            return ticket

    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Ticket not found",
    )
