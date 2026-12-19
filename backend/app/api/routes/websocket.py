
import asyncio
import json
import logging
from datetime import datetime, timezone
from uuid import UUID, uuid4

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from app.core.config import settings
from app.core.roles import UserRole
from app.db.session import SessionLocal
from app.models.conversation import Conversation
from app.models.conversation_message import ConversationMessage
from app.models.outbox_event import OutboxEvent
from app.models.user import User
from app.services.websocket_connection_registry import (
    acquire_connection,
    renew_connection,
    release_connection,
)
from app.services.websocket_manager import manager
from app.services.websocket_rate_limiter import allow_websocket_message
from app.services.websocket_ticket_service import consume_websocket_ticket


router = APIRouter()
logger = logging.getLogger(__name__)


async def _renew_lease(connection_id: UUID, websocket: WebSocket):
    """Renew the distributed connection lease while the socket is alive."""

    try:
        while True:
            await asyncio.sleep(settings.ws_connection_renew_seconds)

            if not await renew_connection(connection_id):
                await websocket.close(
                    code=1013,
                    reason="Connection lease lost",
                )
                return

    except asyncio.CancelledError:
        raise

    except Exception:
        logger.exception("WebSocket connection lease renewal failed")

        try:
            await websocket.close(
                code=1013,
                reason="Connection registry unavailable",
            )
        except Exception:
            pass


def _load_authorized_user_and_conversation(
    conversation_id: UUID,
    user_id: UUID,
    tenant_id: UUID,
    role: str,
) -> bool:
    """Check whether the user can access this tenant's conversation."""

    with SessionLocal() as db:

        user = db.scalar(
            select(User).where(
                User.id == user_id,
                User.tenant_id == tenant_id,
                User.is_active.is_(True),
            )
        )

        if user is None or user.role != role:
            return False

        conversation = db.scalar(
            select(Conversation).where(
                Conversation.id == conversation_id,
                Conversation.tenant_id == tenant_id,
            )
        )

        if conversation is None:
            return False

        if role == UserRole.CUSTOMER.value:
            return conversation.customer_id == user_id

        if role == UserRole.SUPPORT_AGENT.value:
            return conversation.assigned_agent_id == user_id

        return role == UserRole.TENANT_ADMIN.value


@router.websocket("/ws/conversations/{conversation_id}")
async def conversation_websocket(
    websocket: WebSocket,
    conversation_id: UUID,
):
    """
    Secure real-time conversation WebSocket endpoint.

    Authentication uses a short-lived, single-use Redis ticket.
    """

    # ---------------------------------------------------------
    # 1. Consume the single-use authentication ticket
    # ---------------------------------------------------------

    ticket = websocket.query_params.get("ticket")

    authenticated = await consume_websocket_ticket(ticket or "")

    if authenticated is None:
        await websocket.close(
            code=1008,
            reason="Invalid or expired ticket",
        )
        return

    # ---------------------------------------------------------
    # 2. Extract authenticated identity
    # ---------------------------------------------------------

    try:
        user_id = UUID(authenticated["user_id"])
        tenant_id = UUID(authenticated["tenant_id"])
        role = str(authenticated["role"])

    except (KeyError, ValueError, TypeError):
        await websocket.close(
            code=1008,
            reason="Invalid ticket data",
        )
        return

    # ---------------------------------------------------------
    # 3. Verify tenant and conversation access
    # ---------------------------------------------------------

    if not _load_authorized_user_and_conversation(
        conversation_id,
        user_id,
        tenant_id,
        role,
    ):
        await websocket.close(
            code=1008,
            reason="Conversation access denied",
        )
        return

    # ---------------------------------------------------------
    # 4. Check local connection capacity
    # ---------------------------------------------------------

    if manager.connection_count() >= settings.ws_max_connections_per_process:
        await websocket.close(
            code=1013,
            reason="Instance connection capacity reached",
        )
        return

    # ---------------------------------------------------------
    # 5. Acquire global distributed connection lease
    # ---------------------------------------------------------

    connection_id = uuid4()

    try:
        if not await acquire_connection(connection_id):
            await websocket.close(
                code=1013,
                reason="Global connection capacity reached",
            )
            return

    except Exception:
        logger.exception(
            "Could not acquire global WebSocket connection lease"
        )

        await websocket.close(
            code=1013,
            reason="Connection registry unavailable",
        )
        return

    # ---------------------------------------------------------
    # 6. Accept and register WebSocket connection
    # ---------------------------------------------------------

    await websocket.accept()

    manager.register(conversation_id, websocket)

    lease_task = asyncio.create_task(
        _renew_lease(connection_id, websocket)
    )

    try:

        await websocket.send_json(
            {
                "type": "connection_ready",
                "heartbeat_interval_seconds": 20,
            }
        )

        # -----------------------------------------------------
        # 7. Listen for incoming WebSocket messages
        # -----------------------------------------------------

        while True:

            raw = await asyncio.wait_for(
                websocket.receive_text(),
                timeout=settings.ws_heartbeat_timeout_seconds,
            )

            # -------------------------------------------------
            # 8. Validate incoming message size
            # -------------------------------------------------

            if len(raw.encode("utf-8")) > settings.ws_max_message_bytes:

                await websocket.send_json(
                    {
                        "type": "error",
                        "code": "MESSAGE_TOO_LARGE",
                    }
                )

                await websocket.close(
                    code=1009,
                    reason="Message too large",
                )

                break

            # -------------------------------------------------
            # 9. Parse JSON
            # -------------------------------------------------

            try:
                data = json.loads(raw)

            except json.JSONDecodeError:

                await websocket.send_json(
                    {
                        "type": "error",
                        "code": "INVALID_JSON",
                    }
                )

                continue

            if not isinstance(data, dict):

                await websocket.send_json(
                    {
                        "type": "error",
                        "code": "INVALID_MESSAGE",
                    }
                )

                continue

            message_type = data.get("type")

            # -------------------------------------------------
            # 10. Handle heartbeat
            # -------------------------------------------------

            if message_type == "ping":

                await websocket.send_json(
                    {
                        "type": "pong",
                    }
                )

                continue

            # -------------------------------------------------
            # 11. Validate supported message type
            # -------------------------------------------------

            if message_type != "chat_message":

                await websocket.send_json(
                    {
                        "type": "error",
                        "code": "UNSUPPORTED_MESSAGE_TYPE",
                    }
                )

                continue

            # -------------------------------------------------
            # 12. Tenant admin is read-only
            # -------------------------------------------------

            if role == UserRole.TENANT_ADMIN.value:

                await websocket.send_json(
                    {
                        "type": "error",
                        "code": "READ_ONLY_ROLE",
                    }
                )

                continue

            # -------------------------------------------------
            # 13. Validate message content
            # -------------------------------------------------

            content = data.get("content")

            if (
                not isinstance(content, str)
                or not content.strip()
                or len(content.strip()) > 10000
            ):

                await websocket.send_json(
                    {
                        "type": "error",
                        "code": "INVALID_CONTENT",
                    }
                )

                continue

            content = content.strip()

            # -------------------------------------------------
            # 14. Apply distributed rate limiting
            # -------------------------------------------------

            if not await allow_websocket_message(
                str(user_id),
                str(conversation_id),
            ):

                await websocket.send_json(
                    {
                        "type": "error",
                        "code": "RATE_LIMITED",
                    }
                )

                continue

            # -------------------------------------------------
            # 15. Revalidate user and conversation permissions
            # -------------------------------------------------

            with SessionLocal() as db:

                conversation = db.scalar(
                    select(Conversation)
                    .where(
                        Conversation.id == conversation_id,
                        Conversation.tenant_id == tenant_id,
                    )
                    .with_for_update()
                )

                user = db.scalar(
                    select(User).where(
                        User.id == user_id,
                        User.tenant_id == tenant_id,
                        User.is_active.is_(True),
                    )
                )

                if conversation is None or user is None or user.role != role:

                    await websocket.close(
                        code=1008,
                        reason="Access revoked",
                    )

                    break

                if (
                    role == UserRole.CUSTOMER.value
                    and conversation.customer_id != user_id
                ):

                    await websocket.close(
                        code=1008,
                        reason="Conversation access revoked",
                    )

                    break

                if (
                    role == UserRole.SUPPORT_AGENT.value
                    and conversation.assigned_agent_id != user_id
                ):

                    await websocket.close(
                        code=1008,
                        reason="Conversation assignment changed",
                    )

                    break

                # ---------------------------------------------
                # 16. Prevent messages in closed conversations
                # ---------------------------------------------

                if conversation.status == "closed":

                    await websocket.send_json(
                        {
                            "type": "error",
                            "code": "CONVERSATION_CLOSED",
                        }
                    )

                    continue

                # ---------------------------------------------
                # 17. Generate explicit UTC timestamp
                # ---------------------------------------------

                now = datetime.now(timezone.utc)

                # ---------------------------------------------
                # 18. Create conversation message
                # ---------------------------------------------

                message = ConversationMessage(
                    tenant_id=tenant_id,
                    conversation_id=conversation_id,
                    sender_id=user_id,
                    sender_type=(
                        "customer"
                        if role == UserRole.CUSTOMER.value
                        else "agent"
                    ),
                    content=content,
                    created_at=now,
                )

                db.add(message)

                # ---------------------------------------------
                # 19. Update conversation timestamp
                # ---------------------------------------------

                conversation.updated_at = now

                # Flush generates the message ID before
                # creating the outbox event.

                db.flush()

                # ---------------------------------------------
                # 20. Build event payload
                # ---------------------------------------------

                event_payload = {
                    "type": "chat_message",
                    "conversation_id": str(conversation_id),
                    "message_id": str(message.id),
                    "sender_id": str(user_id),
                    "sender_type": message.sender_type,
                    "content": message.content,
                    "created_at": message.created_at.isoformat(),
                }

                # ---------------------------------------------
                # 21. Create transactional outbox event
                # ---------------------------------------------

                outbox_event = OutboxEvent(
                    event_type="conversation.message.created",
                    aggregate_id=str(conversation_id),
                    payload=event_payload,
                    status="pending",
                )

                db.add(outbox_event)

                # ---------------------------------------------
                # 22. Commit message and outbox atomically
                # ---------------------------------------------

                db.commit()

            # The outbox worker publishes the committed event
            # through Redis Pub/Sub.

    # ---------------------------------------------------------
    # 23. Handle WebSocket exceptions
    # ---------------------------------------------------------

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

        logger.exception(
            "Unexpected WebSocket handler error"
        )

        try:
            await websocket.close(
                code=1011,
                reason="Internal server error",
            )

        except Exception:
            pass

    # ---------------------------------------------------------
    # 24. Clean up connection and distributed lease
    # ---------------------------------------------------------

    finally:

        lease_task.cancel()

        try:
            await lease_task

        except asyncio.CancelledError:
            pass

        manager.disconnect(
            conversation_id,
            websocket,
        )

        try:
            await release_connection(connection_id)

        except Exception:
            logger.exception(
                "Failed to release WebSocket connection lease"
            )
