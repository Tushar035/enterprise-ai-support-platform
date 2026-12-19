
import asyncio
import json
import logging
from uuid import UUID

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from app.core.config import settings
from app.core.security import decode_access_token
from app.core.roles import UserRole
from app.db.session import SessionLocal
from app.models.conversation import Conversation
from app.models.conversation_message import ConversationMessage
from app.models.user import User
from app.services.websocket_manager import manager
from app.services.websocket_rate_limiter import (
    allow_websocket_message,
)


router = APIRouter()
logger = logging.getLogger(__name__)


async def authenticate_websocket(
    websocket: WebSocket,
):
    try:
        raw_message = await asyncio.wait_for(
            websocket.receive_text(),
            timeout=settings.ws_auth_timeout_seconds,
        )

        if len(raw_message.encode("utf-8")) > settings.ws_max_message_bytes:
            return None

        data = json.loads(raw_message)

        if not isinstance(data, dict):
            return None

        if data.get("type") != "authenticate":
            return None

        token = data.get("token")

        if not isinstance(token, str) or not token:
            return None

        payload = decode_access_token(token)

        user_id = UUID(payload["sub"])
        tenant_id = UUID(payload["tenant_id"])

        with SessionLocal() as db:
            user = db.scalar(
                select(User).where(
                    User.id == user_id,
                    User.tenant_id == tenant_id,
                    User.is_active.is_(True),
                )
            )

            if user is None:
                return None

            return {
                "user_id": user.id,
                "tenant_id": user.tenant_id,
                "role": user.role,
            }

    except (
        asyncio.TimeoutError,
        ValueError,
        KeyError,
        TypeError,
        json.JSONDecodeError,
        Exception,
    ):
        return None


def can_access_conversation(
    db,
    conversation_id: UUID,
    user_id: UUID,
    tenant_id: UUID,
    role: str,
):
    conversation = db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.tenant_id == tenant_id,
        )
    )

    if conversation is None:
        return None

    if role == UserRole.CUSTOMER.value:
        if conversation.customer_id != user_id:
            return None

    elif role == UserRole.SUPPORT_AGENT.value:
        if conversation.assigned_agent_id != user_id:
            return None

    elif role != UserRole.TENANT_ADMIN.value:
        return None

    return conversation


@router.websocket("/ws/conversations/{conversation_id}")
async def conversation_websocket(
    websocket: WebSocket,
    conversation_id: UUID,
):
    await websocket.accept()

    authenticated_user = await authenticate_websocket(websocket)

    if authenticated_user is None:
        await websocket.close(code=1008, reason="Authentication failed")
        return

    user_id = authenticated_user["user_id"]
    tenant_id = authenticated_user["tenant_id"]
    role = authenticated_user["role"]

    with SessionLocal() as db:
        conversation = can_access_conversation(
            db,
            conversation_id,
            user_id,
            tenant_id,
            role,
        )

        if conversation is None:
            await websocket.close(
                code=1008,
                reason="Conversation access denied",
            )
            return

    if manager.connection_count() >= settings.ws_max_connections_per_process:
        await websocket.close(
            code=1013,
            reason="Server connection capacity reached",
        )
        return

    manager.register(conversation_id, websocket)

    try:
        while True:
            raw_message = await asyncio.wait_for(
                websocket.receive_text(),
                timeout=settings.ws_heartbeat_timeout_seconds,
            )

            message_size = len(raw_message.encode("utf-8"))

            if message_size > settings.ws_max_message_bytes:
                await websocket.send_json({
                    "type": "error",
                    "code": "MESSAGE_TOO_LARGE",
                    "message": "Message exceeds the allowed size.",
                })
                await websocket.close(code=1009)
                break

            try:
                data = json.loads(raw_message)
            except json.JSONDecodeError:
                await websocket.send_json({
                    "type": "error",
                    "code": "INVALID_JSON",
                    "message": "Message must contain valid JSON.",
                })
                continue

            if not isinstance(data, dict):
                await websocket.send_json({
                    "type": "error",
                    "code": "INVALID_MESSAGE",
                    "message": "Message must be a JSON object.",
                })
                continue

            message_type = data.get("type")

            if message_type == "ping":
                await websocket.send_json({"type": "pong"})
                continue

            if message_type != "chat_message":
                await websocket.send_json({
                    "type": "error",
                    "code": "UNSUPPORTED_MESSAGE_TYPE",
                    "message": "Unsupported message type.",
                })
                continue

            if role == UserRole.TENANT_ADMIN.value:
                await websocket.send_json({
                    "type": "error",
                    "code": "READ_ONLY_ROLE",
                    "message": "Tenant administrators cannot send chat messages.",
                })
                continue

            content = data.get("content")

            if not isinstance(content, str):
                await websocket.send_json({
                    "type": "error",
                    "code": "INVALID_CONTENT",
                    "message": "Message content must be a string.",
                })
                continue

            content = content.strip()

            if not content or len(content) > 10000:
                await websocket.send_json({
                    "type": "error",
                    "code": "INVALID_CONTENT_LENGTH",
                    "message": "Message must contain 1 to 10000 characters.",
                })
                continue

            allowed = await allow_websocket_message(
                str(user_id),
                str(conversation_id),
            )

            if not allowed:
                await websocket.send_json({
                    "type": "error",
                    "code": "RATE_LIMITED",
                    "message": "Too many messages. Please slow down.",
                })
                continue

            with SessionLocal() as db:
                conversation = db.scalar(
                    select(Conversation)
                    .where(
                        Conversation.id == conversation_id,
                        Conversation.tenant_id == tenant_id,
                    )
                    .with_for_update()
                )

                if conversation is None:
                    await websocket.close(
                        code=1008,
                        reason="Conversation not found",
                    )
                    break

                if conversation.status == "closed":
                    await websocket.send_json({
                        "type": "error",
                        "code": "CONVERSATION_CLOSED",
                        "message": "This conversation is closed.",
                    })
                    continue

                if role == UserRole.CUSTOMER.value:
                    if conversation.customer_id != user_id:
                        await websocket.close(code=1008)
                        break

                elif role == UserRole.SUPPORT_AGENT.value:
                    if conversation.assigned_agent_id != user_id:
                        await websocket.close(code=1008)
                        break

                message = ConversationMessage(
                    tenant_id=tenant_id,
                    conversation_id=conversation_id,
                    sender_id=user_id,
                    sender_type=role,
                    content=content,
                )

                db.add(message)
                conversation.updated_at = message.created_at
                db.commit()
                db.refresh(message)

                event_payload = {
                    "type": "chat_message",
                    "conversation_id": str(conversation_id),
                    "message_id": str(message.id),
                    "sender_id": str(user_id),
                    "sender_type": role,
                    "content": message.content,
                    "created_at": message.created_at.isoformat(),
                }

            # PostgreSQL commit has completed before publishing.
            try:
                await manager.publish(event_payload)
            except Exception:
                logger.exception(
                    "Message saved, but real-time publish failed"
                )

                await websocket.send_json({
                    "type": "warning",
                    "code": "REALTIME_DELIVERY_UNAVAILABLE",
                    "message": (
                        "Your message was saved, but live delivery "
                        "may be delayed. Refresh the conversation."
                    ),
                })

    except asyncio.TimeoutError:
        try:
            await websocket.close(
                code=1001,
                reason="Heartbeat timeout",
            )
        except Exception:
            pass

    except WebSocketDisconnect:
        pass

    except Exception:
        logger.exception("Unexpected WebSocket error")

        try:
            await websocket.close(code=1011)
        except Exception:
            pass

    finally:
        manager.disconnect(conversation_id, websocket)
