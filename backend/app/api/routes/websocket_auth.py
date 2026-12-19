from fastapi import APIRouter, Depends, HTTPException, status

from app.core.dependencies import get_current_user
from app.core.config import settings
from app.models.user import User
from app.services.websocket_ticket_service import issue_websocket_ticket

router = APIRouter()


@router.post("/ws-ticket", status_code=status.HTTP_201_CREATED)
async def create_websocket_ticket(current_user: User = Depends(get_current_user)):
    try:
        ticket = await issue_websocket_ticket(
            user_id=str(current_user.id),
            tenant_id=str(current_user.tenant_id),
            role=current_user.role,
        )
    except Exception as exc:
        raise HTTPException(status_code=503, detail="WebSocket authentication is temporarily unavailable") from exc
    return {"ticket": ticket, "expires_in": settings.ws_ticket_ttl_seconds}
