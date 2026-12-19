
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.conversation_audit_log import ConversationAuditLog


def record_conversation_audit(
    db: Session,
    tenant_id: UUID,
    conversation_id: UUID,
    actor_id: UUID,
    action: str,
    old_value: str | None = None,
    new_value: str | None = None,
):
    audit_record = ConversationAuditLog(
        tenant_id=tenant_id,
        conversation_id=conversation_id,
        actor_id=actor_id,
        action=action,
        old_value=old_value,
        new_value=new_value,
    )

    db.add(audit_record)

    return audit_record
