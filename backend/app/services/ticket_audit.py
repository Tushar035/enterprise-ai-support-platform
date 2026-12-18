
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.ticket_audit_log import TicketAuditLog


def record_ticket_audit(
    db: Session,
    tenant_id: UUID,
    ticket_id: UUID,
    actor_id: UUID,
    action: str,
    old_value: str | None = None,
    new_value: str | None = None,
) -> TicketAuditLog:
    """
    Add an audit record to the current database transaction.

    This function does not commit. The calling endpoint
    controls the transaction.
    """

    audit_record = TicketAuditLog(
        tenant_id=tenant_id,
        ticket_id=ticket_id,
        actor_id=actor_id,
        action=action,
        old_value=old_value,
        new_value=new_value,
    )

    db.add(audit_record)

    return audit_record
