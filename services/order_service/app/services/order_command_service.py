"""CQRS write-side command service.
 
Handles incoming commands (create/cancel), validates them, persists the
aggregate and enqueues outbox events in the SAME transaction so nothing is
lost if the Kafka broker is momentarily unreachable.
"""
 
from __future__ import annotations
 
import uuid
from datetime import UTC, datetime
 
import structlog
 
from services.order_service.app.models import Order, OrderItem, OrderStatus
from services.order_service.app.repositories.order_repo import OrderRepository
from shared.core.exceptions import IdempotencyConflictError, NotFoundError
 
logger = structlog.get_logger(__name__)
 
 
class OrderCommandService:
    def __init__(self, repo: OrderRepository) -> None:
        self._repo = repo
 
    async def create_order(
        self,
        *,
        customer_id: str,
        idempotency_key: str,
        items: list[dict],
        currency: str = "EUR",
    ) -> Order:
        """Create an order or return the existing one for the same key."""
 
        existing = await self._repo.get_by_idempotency_key(idempotency_key)
        if existing is not None:
            if not _payload_matches(existing, items):
                raise IdempotencyConflictError(
                    f"idempotency key '{idempotency_key}' reused with different payload"
                )
            logger.info("order_replayed", order_id=str(existing.id))
            return existing
 
        order = Order(
            id=uuid.uuid4(),
            customer_id=customer_id,
            status=OrderStatus.PENDING,
            total_amount_cents=sum(i["quantity"] * i["unit_price_cents"] for i in items),
            currency=currency,
            idempotency_key=idempotency_key,
            correlation_id=str(uuid.uuid4()),
        )
        order_items = [
            OrderItem(
                id=uuid.uuid4(),
                sku=i["sku"],
                name=i["name"],
                quantity=i["quantity"],
                unit_price_cents=i["unit_price_cents"],
            )
            for i in items
        ]
 
        created = await self._repo.add(order, order_items)
        await _emit_order_created(self._repo, created)
        logger.info(
            "order_created",
            order_id=str(created.id),
            customer=customer_id,
            total_cents=created.total_amount_cents,
        )
        return created
 
    async def cancel_order(self, order_id: uuid.UUID, reason: str) -> Order:
        """Cancel an order that is still PENDING/VALIDATED."""
 
        try:
            return await self._repo.update_status(
                order_id,
                OrderStatus.CANCELLED,
                reason=reason,
            )
        except LookupError as exc:
            raise NotFoundError(f"order {order_id} not found") from exc
 
 
def _payload_matches(order: Order, items: list[dict]) -> bool:
    """Compare retry payload to the stored one."""
 
    if len(order.items) != len(items):
        return False
    stored = [
        {
            "sku": item.sku,
            "quantity": item.quantity,
            "unit_price_cents": item.unit_price_cents,
        }
        for item in order.items
    ]
    normalised = [
        {
            "sku": i["sku"],
            "quantity": i["quantity"],
            "unit_price_cents": i["unit_price_cents"],
        }
        for i in items
    ]
    return stored == normalised or stored == normalised[::-1]


async def _emit_order_created(repo: OrderRepository, order: Order) -> None:
    from shared.db.outbox import build_outbox_event, insert_outbox

    session = repo._session  # repository keeps the caller's transaction
    event = build_outbox_event(
        aggregate_type="ORDER",
        aggregate_id=order.id,
        event_type="ORDER_CREATED",
        event_version=1,
        topic="orders.events",
        schema_name="order_created",
        trace_id=order.correlation_id,
        payload={
            "event_id": str(uuid.uuid4()),
            "order_id": str(order.id),
            "customer_id": order.customer_id,
            "correlation_id": order.correlation_id,
            "total_amount_cents": order.total_amount_cents,
            "currency": order.currency,
            "items": [
                {
                    "sku": i.sku,
                    "name": i.name,
                    "quantity": i.quantity,
                    "unit_price_cents": i.unit_price_cents,
                }
                for i in order.items
            ],
            "occurred_at": datetime.now(UTC).isoformat(),
        },
    )
    await insert_outbox(session, event)









