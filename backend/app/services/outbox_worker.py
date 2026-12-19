import asyncio
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.core.redis import redis_client
from app.db.session import SessionLocal
from app.models.outbox_event import OutboxEvent
from app.services.websocket_manager import CHANNEL_NAME

logger = logging.getLogger(__name__)


class OutboxWorker:
    """At-least-once publisher. PostgreSQL is the durable source of truth."""

    def __init__(self, poll_seconds: float = 1.0, batch_size: int = 50):
        self.poll_seconds = poll_seconds
        self.batch_size = batch_size
        self._task: asyncio.Task | None = None
        self._stopping = asyncio.Event()

    async def start(self):
        if self._task is None:
            self._stopping.clear()
            self._task = asyncio.create_task(self._run(), name="outbox-worker")

    async def stop(self):
        if self._task is not None:
            self._stopping.set()
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _run(self):
        while not self._stopping.is_set():
            try:
                processed = await self._publish_batch()
                if not processed:
                    await asyncio.sleep(self.poll_seconds)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Outbox polling failed")
                await asyncio.sleep(self.poll_seconds)

    async def _publish_batch(self) -> bool:
        processed = False
        # Row locks are held until Redis publish and DB status update complete.
        # If the worker crashes, the transaction rolls back and the event retries.
        with SessionLocal() as db:
            rows = db.scalars(
                select(OutboxEvent)
                .where(
                    OutboxEvent.status == "pending",
                    OutboxEvent.available_at <= datetime.now(timezone.utc),
                )
                .order_by(OutboxEvent.created_at)
                .limit(self.batch_size)
                .with_for_update(skip_locked=True)
            ).all()
            if not rows:
                return False

            for event in rows:
                processed = True
                event.attempts += 1
                try:
                    await redis_client.publish(CHANNEL_NAME, __import__("json").dumps(event.payload))
                    event.status = "published"
                    event.published_at = datetime.now(timezone.utc)
                    event.last_error = None
                except Exception as exc:
                    event.last_error = str(exc)[:2000]
                    # Exponential retry, capped at 5 minutes.
                    delay = min(300, 2 ** min(event.attempts, 8))
                    event.available_at = datetime.now(timezone.utc) + timedelta(seconds=delay)
                    logger.warning("Outbox event %s publish failed; retry in %ss", event.id, delay)
            db.commit()
        return processed


outbox_worker = OutboxWorker()
