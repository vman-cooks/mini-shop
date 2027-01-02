"""Consume `orders.events` and drive the PaymentService saga participant."""
 
from __future__ import annotations
 
import asyncio
 
import structlog
 
from services.payment_service.app.services.payment_processor import PaymentProcessor
from shared.db.postgres import get_session_factory
 
logger = structlog.get_logger(__name__)
 
 
async def _process_event(event: dict, gateway) -> None:
    session_factory = get_session_factory()
    async with session_factory() as session:
        processor = PaymentProcessor(gateway=gateway, session=session)
        await processor.process_order_created(event)
        await session.commit()
 
 
async def run_payment_consumer(gateway) -> None:
    """Wire the consumer to the gateway and run forever."""
 
    from shared.core.config import get_settings
    from shared.kafka.consumer import EventConsumer
 
    settings = get_settings()
    consumer = EventConsumer(settings)
    consumer.register_handler(
        "orders.events",
        lambda event: _process_event(event, gateway),
    )
    async for topic, payload in consumer.consume():
        await _process_event(payload, gateway)
 
 
if __name__ == "__main__":
    from services.payment_service.app.api.v1.payments import DemoGateway
 
    asyncio.run(run_payment_consumer(DemoGateway()))
 
 





