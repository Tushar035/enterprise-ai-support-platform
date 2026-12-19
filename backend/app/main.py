from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.redis import check_redis_connection, close_redis_connection
from app.services.websocket_manager import manager
from app.services.outbox_worker import outbox_worker
from app.api.routes import (
    health, tenants, users, tickets, conversations, auth,
    conversation_messages, websocket, websocket_auth,
)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await check_redis_connection()
    await manager.start()
    await outbox_worker.start()
    logger.info("Application startup completed")
    try:
        yield
    finally:
        await outbox_worker.stop()
        await manager.stop()
        await close_redis_connection()
        logger.info("Application shutdown completed")


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[x.strip() for x in settings.cors_origins.split(",") if x.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router, prefix="/api/v1", tags=["Health"])
app.include_router(tenants.router, prefix="/api/v1", tags=["Tenants"])
app.include_router(users.router, prefix="/api/v1", tags=["Users"])
app.include_router(auth.router, prefix="/api/v1", tags=["Authentication"])
app.include_router(tickets.router, prefix="/api/v1", tags=["Tickets"])
app.include_router(conversations.router, prefix="/api/v1", tags=["Conversations"])
app.include_router(conversation_messages.router, prefix="/api/v1", tags=["Conversation Messages"])
app.include_router(websocket_auth.router, prefix="/api/v1", tags=["WebSocket Authentication"])
app.include_router(websocket.router, prefix="/api/v1", tags=["WebSockets"])
