
import asyncio
import json
import logging
from collections import defaultdict
from uuid import UUID

from fastapi import WebSocket
from redis.asyncio.client import PubSub

from app.core.redis import redis_client


logger = logging.getLogger(__name__)

CHANNEL_NAME = "enterprise:conversation:events"


class ConnectionManager:
    def __init__(self):
        self.active_connections: dict[
            UUID, set[WebSocket]
        ] = defaultdict(set)

        self._send_locks: dict[WebSocket, asyncio.Lock] = {}
        self._listener_task: asyncio.Task | None = None
        self._pubsub: PubSub | None = None

    async def start(self):
        if self._listener_task is not None:
            return

        self._pubsub = redis_client.pubsub()
        await self._pubsub.subscribe(CHANNEL_NAME)

        self._listener_task = asyncio.create_task(
            self._listen_for_events()
        )

        logger.info("WebSocket Redis listener started")

    async def stop(self):
        if self._listener_task is not None:
            self._listener_task.cancel()

            try:
                await self._listener_task
            except asyncio.CancelledError:
                pass

            self._listener_task = None

        if self._pubsub is not None:
            await self._pubsub.unsubscribe(CHANNEL_NAME)
            await self._pubsub.aclose()
            self._pubsub = None

        sockets = [
            websocket
            for connections in self.active_connections.values()
            for websocket in list(connections)
        ]

        for websocket in sockets:
            try:
                await websocket.close(code=1001)
            except Exception:
                pass

        self.active_connections.clear()
        self._send_locks.clear()

        logger.info("WebSocket Redis listener stopped")

    def register(
        self,
        conversation_id: UUID,
        websocket: WebSocket,
    ):
        self.active_connections[conversation_id].add(websocket)
        self._send_locks[websocket] = asyncio.Lock()

    def disconnect(
        self,
        conversation_id: UUID,
        websocket: WebSocket,
    ):
        connections = self.active_connections.get(conversation_id)

        if connections is not None:
            connections.discard(websocket)

            if not connections:
                self.active_connections.pop(conversation_id, None)

        self._send_locks.pop(websocket, None)

    def connection_count(self) -> int:
        return sum(
            len(connections)
            for connections in self.active_connections.values()
        )

    async def publish(self, message: dict):
        await redis_client.publish(
            CHANNEL_NAME,
            json.dumps(message),
        )

    async def _listen_for_events(self):
        if self._pubsub is None:
            return

        try:
            async for event in self._pubsub.listen():
                if event.get("type") != "message":
                    continue

                try:
                    payload = json.loads(event["data"])
                    conversation_id = UUID(
                        payload["conversation_id"]
                    )
                except (ValueError, KeyError, TypeError):
                    logger.warning("Discarding invalid WebSocket event")
                    continue

                await self._broadcast_local(
                    conversation_id,
                    payload,
                )

        except asyncio.CancelledError:
            raise

        except Exception:
            logger.exception("WebSocket Redis listener failed")
            raise

    async def _broadcast_local(
        self,
        conversation_id: UUID,
        message: dict,
    ):
        connections = list(
            self.active_connections.get(conversation_id, set())
        )

        for websocket in connections:
            lock = self._send_locks.get(websocket)

            if lock is None:
                continue

            try:
                async with lock:
                    await websocket.send_json(message)

            except Exception:
                logger.info("Removing disconnected WebSocket client")
                self.disconnect(conversation_id, websocket)


manager = ConnectionManager()
