#!/usr/bin/env python
"""
Seed the platform with demo data.
 
Creates a handful of orders in the `orderdb` database (each written together
with its outbox record via the transactional outbox pattern, exactly like the
order service does) and publishes a few `payment_processed` events to Kafka so
the fraud-analytics pipeline has traffic to ingest.
 
Usage:
    make seed            # or: uv run python scripts/seed_data.py
 
Requires the local stack (`make up-infra`) to be running.
"""
 
from __future__ import annotations
 
import asyncio
import uuid
from datetime import UTC, datetime
 
from shared.core.config import Settings
from shared.core.logging import configure_logging, get_logger
from shared.db.outbox import build_outbox_event, insert_outbox
from shared.db.postgres import dispose_engine, get_engine
from shared.kafka.producer import EventProducer
 
logger = get_logger(__name__)
 
# Demo customer names used as order owners.
CUSTOMERS = ["alice", "bob", "carol", "dave", "erin"]
 
SEED_ORDERS_SQL = """
INSERT INTO orders (id, customer_id, status, total_amount, currency, idempotency_key,
                    correlation_id, created_at, updated_at)
VALUES (:id, :customer_id, 'PENDING', :total_amount, 'EUR', :idempotency_key,
        :correlation_id, now(), now())
ON CONFLICT (idempotency_key) DO NOTHING
"""
 
 
async def seed_orders(settings: Settings) -> int:
    """Insert demo orders + matching OrderCreated outbox events.
 
    Returns the number of orders inserted.
    """
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import async_sessionmaker
 
    engine = get_engine(settings.postgres_dsn("orderdb"))
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
 
    inserted = 0
    async with session_factory() as session:
        for idx, customer in enumerate(CUSTOMERS, start=1):
            order_id = uuid.uuid4()
            correlation_id = uuid.uuid4()
            amount_cents = idx * 1250  # €12.50, €25.00, ...
            params = {
                "id": order_id,
                "customer_id": customer,
                "total_amount": amount_cents,  # minor units (cents)
                "idempotency_key": f"seed-order-{idx}",
                "correlation_id": correlation_id,
            }
            result = await session.execute(text(SEED_ORDERS_SQL), params)
            if result.rowcount == 0:
                continue  # already seeded
            inserted += 1
            event = build_outbox_event(
                aggregate_type="ORDER",
                aggregate_id=order_id,
                event_type="ORDER_CREATED",
                event_version=1,
                topic="orders.events",
                schema_name="order_created",
                trace_id=str(correlation_id),
                payload={
                    "event_id": str(uuid.uuid4()),
                    "order_id": str(order_id),
                    "customer_id": customer,
                    "correlation_id": str(correlation_id),
                    "total_amount_cents": amount_cents,
                    "currency": "EUR",
                    "items": [
                        {
                            "sku": f"SKU-{idx:03d}",
                            "name": f"Demo product {idx}",
                            "quantity": idx,
                            "unit_price_cents": amount_cents // idx,
                        }
                    ],
                    "occurred_at": datetime.now(UTC).isoformat(),
                },
            )
            await insert_outbox(session, event)
        await session.commit()
 
    logger.info("seed_orders_complete", inserted=inserted, total=len(CUSTOMERS))
    return inserted
 
 
async def seed_payment_events(settings: Settings) -> None:
    """Publish demo payment_processed events to Kafka."""
    producer = EventProducer(settings)
    await producer.start()
    try:
        for idx, customer in enumerate(CUSTOMERS, start=1):
            await producer.produce(
                topic="payments.events",
                key=str(idx),
                schema_name="payment_processed",
                payload={
                    "event_id": str(uuid.uuid4()),
                    "payment_id": str(uuid.uuid4()),
                    "order_id": str(uuid.uuid4()),
                    "customer_id": customer,
                    "correlation_id": str(uuid.uuid4()),
                    "amount_cents": idx * 1250,
                    "currency": "EUR",
                    "provider_reference": f"ch_seed_{idx:04d}",
                    "processed_at": datetime.now(UTC).isoformat(),
                },
            )
        logger.info("seed_payment_events_complete", count=len(CUSTOMERS))
    finally:
        await producer.stop()


async def main() -> None:
    settings = Settings()
    configure_logging(settings)
    inserted = await seed_orders(settings)
    await seed_payment_events(settings)
    await dispose_engine()
    logger.info("seed_complete", orders_inserted=inserted)


if __name__ == "__main__":
    asyncio.run(main())







