
from fastapi import HTTPException, status

from app.core.conversation_enums import ConversationStatus


ALLOWED_TRANSITIONS = {
    ConversationStatus.OPEN: {
        ConversationStatus.IN_PROGRESS,
        ConversationStatus.RESOLVED,
        ConversationStatus.CLOSED,
    },
    ConversationStatus.IN_PROGRESS: {
        ConversationStatus.WAITING_FOR_AGENT,
        ConversationStatus.RESOLVED,
        ConversationStatus.CLOSED,
    },
    ConversationStatus.WAITING_FOR_AGENT: {
        ConversationStatus.IN_PROGRESS,
        ConversationStatus.RESOLVED,
        ConversationStatus.CLOSED,
    },
    ConversationStatus.RESOLVED: {
        ConversationStatus.OPEN,
        ConversationStatus.IN_PROGRESS,
        ConversationStatus.CLOSED,
    },
    ConversationStatus.CLOSED: {
        ConversationStatus.OPEN,
    },
}


def validate_conversation_transition(
    current_status: str,
    new_status: ConversationStatus,
) -> None:
    try:
        current = ConversationStatus(current_status)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current conversation status is invalid",
        )

    if current == new_status:
        return

    allowed = ALLOWED_TRANSITIONS.get(current, set())

    if new_status not in allowed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Transition from '{current.value}' "
                f"to '{new_status.value}' is not allowed"
            ),
        )
