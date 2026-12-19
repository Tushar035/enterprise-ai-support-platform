import json

from app.core.redis import redis_client


async def consume_websocket_ticket(ticket: str) -> dict | None:
    if not ticket or len(ticket) > 100:
        return None

    key = f"ws:ticket:{ticket}"

    # GETDEL is atomic: a ticket cannot be consumed twice.
    payload = await redis_client.getdel(key)

    if payload is None:
        return None

    try:
        result = json.loads(payload)
    except (ValueError, TypeError):
        return None

    if not isinstance(result, dict):
        return None

    return result