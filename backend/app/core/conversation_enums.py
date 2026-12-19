
from enum import Enum


class ConversationStatus(str, Enum):
    OPEN = "open"
    WAITING_FOR_AGENT = "waiting_for_agent"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    CLOSED = "closed"


class ConversationChannel(str, Enum):
    WEB = "web"
    EMAIL = "email"
    WHATSAPP = "whatsapp"
    MOBILE_APP = "mobile_app"
