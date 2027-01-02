"""Background outbox relay.
 
Polls `outbox_events` for unprocessed rows, PIDs to Kafka, then marks them
processed — delivering at-least-once semantics between the DB transaction and
the message bus.
"""
 
from __future__ import annotations
 
import asyncio
 
import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
 
from shared.core.config import Settings
from shared.db.outbox import OutboxEvent, mark_processed
from shared.kafka.producer import EventProducer
 
logger = structlog.get_logger(__name__)
 
 
class OutboxRelayWorker:
    """Single instance worker; runs in its own asyncio.Task."""
 
    def __init__(self, settings: Settings, session_factory) -> None:
        self._settings = settings
        self._session_factory = session_factory
        self._producer = EventProducer(settings)
        self._running = asyncio.Event()
        self._running.set()
 
    async def start(self) -> None:
        await self._producer.start()
        logger.info("outbox_relay_started", batch=self._settings.outbox_relay_batch_size)
        try:
            while self._running.is_set():
                published = await self._publish_batch()
                if published:
                    continue  # tight loop while there is backlog
                await asyncio.sleep(self._settings.outbox_relay_interval_seconds)
        finally:
            await self._producer.stop()
            logger.info("outbox_relay_stopped")
 
    async def stop(self) -> None:
        self._running.clear()
 
    async def _publish_batch(self) -> int:
        async with self._session_factory() as session:
            events = await self._fetch_batch(session)
            if not events:
                return 0
            for event in events:
                await self._publish_single(event)
            await mark_processed(session, [e.id for e in events])
            return len(events)
 
    async def _fetch_batch(self, session: AsyncSession) -> list[OutboxEvent]:
        stmt = (
            select(OutboxEvent)
            .where(OutboxEvent.processed_at.is_(None))
            .order_by(OutboxEvent.created_at)
            .limit(self._settings.outbox_relay_batch_size)
            .with_for_update(skip_locked=True)
        )
        result = await session.scalars(stmt)
        return list(result)
 
    async def _publish_single(self, event: OutboxEvent) -> None:
        from shared.kafka.producer import produce_with_retry
 
        await produce_with_retry(
            self._producer,
            topic=event.topic,
            key=str(event.aggregate_id),
            schema_name=event.schema_name,
            payload=event.payload,
            retries=3,
        )
        logger.debug(
            "outbox_event_relayed",
            event_id=str(event.id),
            topic=event.topic,
        )
 
 





