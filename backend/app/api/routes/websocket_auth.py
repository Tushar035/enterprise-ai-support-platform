from uuid import uuid4
import json

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.config import settings
from app.core.dependencies import get_current_user
from app.core.redis import redis_client
from app.models.user import User


router = APIRouter()


@router.post("/ws-ticket")
async def create_websocket_ticket(
    current_user: User = Depends(get_current_user),
):
    ticket = str(uuid4())

    payload = {
        "user_id": str(current_user.id),
        "tenant_id": str(current_user.tenant_id),
        "role": current_user.role,
    }

    key = f"ws:ticket:{ticket}"

    await redis_client.set(
        key,
        json.dumps(payload),
        ex=settings.ws_ticket_ttl_seconds,
        nx=True,
    )

    return {
        "ticket": ticket,
        "expires_in": settings.ws_ticket_ttl_seconds,
    }