"""Transactional outbox.
 
Guarantees atomicity between a business write and the "publish this event"
intent: the aggregates table and `outbox_events` are written inside the same
Postgres transaction. A separate relay (`OutboxRelay` in
shared/kafka/outbox_relay.py or service-level workers) polls the table and
forwards rows to Kafka, marking them processed.
 
Schema (created by Alembic migrations, here for reference):
 
    outbox_events(
        id uuid PK,
        aggregate_type text,
        aggregate_id uuid,
        event_type text,
        version int,
        payload jsonb,
        topic text,
        schema_name text,
        trace_id text null,
        created_at timestamptz,
        processed_at timestamptz null
    )
 
Retention: a periodic job deletes rows older than N days once `processed_at`
is set — keeps the table small and index-effective.
"""
 
from __future__ import annotations
 
import uuid
from datetime import UTC, datetime
from typing import Any
 
from sqlalchemy import DateTime, Index, Integer, String, Text, UUID as SQLUUID
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
 
from shared.db.base_model import Base
 
 
class OutboxEvent(Base):
    """Pending domain event awaiting Kafka publication."""
 
    __tablename__ = "outbox_events"
 
    id: Mapped[uuid.UUID] = mapped_column(SQLUUID(as_uuid=True), primary_key=True)
    aggregate_type: Mapped[str] = mapped_column(String(64), index=True)
    aggregate_id: Mapped[uuid.UUID] = mapped_column(SQLUUID(as_uuid=True), index=True)
    event_type: Mapped[str] = mapped_column(String(128), index=True)
    version: Mapped[int] = mapped_column(Integer)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    topic: Mapped[str] = mapped_column(String(128))
    schema_name: Mapped[str] = mapped_column(String(128))
    trace_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), index=True
    )
    processed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
 
    __table_args__ = (
        Index("ix_outbox_pending", "processed_at", postgresql_where=processed_at.is_(None)),
    )
 
 
def build_outbox_event(
    *,
    aggregate_type: str,
    aggregate_id: uuid.UUID,
    event_type: str,
    version: int,
    topic: str,
    schema_name: str,
    payload: dict[str, Any],
    trace_id: str | None = None,
) -> OutboxEvent:
    """Factory: build an unpersisted outbox row for insertion."""
 
    return OutboxEvent(
        id=uuid.uuid4(),
        aggregate_type=aggregate_type,
        aggregate_id=aggregate_id,
        event_type=event_type,
        version=version,
        payload=payload,
        topic=topic,
        schema_name=schema_name,
        trace_id=trace_id,
    )


async def insert_outbox(session, event: OutboxEvent) -> OutboxEvent:
    """Insert an outbox event inside the caller's transaction."""

    session.add(event)
    return event


async def mark_processed(session, ids: list[uuid.UUID]) -> None:
    """Mark outbox rows as published."""

    from sqlalchemy import update

    await session.execute(
        update(OutboxEvent)
        .where(OutboxEvent.id.in_(ids))
        .values(processed_at=datetime.now(UTC))
    )







