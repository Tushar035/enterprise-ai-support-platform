import json
import secrets

from app.core.config import settings
from app.core.redis import redis_client


async def issue_websocket_ticket(*, user_id: str, tenant_id: str, role: str) -> str:
    """Create an opaque, short-lived, single-use ticket; never store the JWT."""
    ticket = secrets.token_urlsafe(32)
    payload = json.dumps({"user_id": user_id, "tenant_id": tenant_id, "role": role})
    created = await redis_client.set(
        f"ws:ticket:{ticket}", payload,
        ex=settings.ws_ticket_ttl_seconds,
        nx=True,
    )
    if not created:
        raise RuntimeError("Could not create WebSocket ticket")
    return ticket


async def consume_websocket_ticket(ticket: str) -> dict | None:
    if not ticket or len(ticket) > 128:
        return None
    raw = await redis_client.getdel(f"ws:ticket:{ticket}")
    if raw is None:
        return None
    try:
        value = json.loads(raw)
    except (ValueError, TypeError):
        return None
    if not isinstance(value, dict):
        return None
    return value
