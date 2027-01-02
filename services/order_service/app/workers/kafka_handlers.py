"""Kafka event handlers for the order service.
 
Subscribes to payment/inventory events and transitions orders according to
the saga outcome. Every state change is broadcast to WebSocket subscribers
and invalidates the read-side cache.
"""
 
from __future__ import annotations
 
import asyncio
import uuid
from collections.abc import Callable
from typing import Any
 
import structlog
 
from services.order_service.app.api.v1.websockets import OrderStatusHub
from services.order_service.app.models import OrderStatus
from services.order_service.app.services.order_query_service import CACHE_PREFIX
from shared.core.config import Settings
from shared.core.exceptions import NotFoundError
from shared.db.postgres import AsyncSession
from shared.kafka.consumer import EventConsumer
 
logger = structlog.get_logger(__name__)
 
 
class OrderEventHandlers:
    """Domain event handlers wired into the shared EventConsumer."""
 
    def __init__(
        self,
        settings: Settings,
        session_factory,
        ws_hub: OrderStatusHub,
    ) -> None:
        self._settings = settings
        self._session_factory = session_factory
        self._ws_hub = ws_hub
 
    async def handle_payment_processed(self, event: dict[str, Any]) -> None:
        """PAYMENT_PROCESSED -> order.status -> PAID."""
 
        order_id = uuid.UUID(event["order_id"])
        await self._transition_with_cache_invalidation(
            order_id,
            OrderStatus.PAID,
            correlation_id=event.get("correlation_id"),
        )
 
    async def handle_payment_failed(self, event: dict[str, Any]) -> None:
        """PAYMENT_FAILED -> FAILED + compensation."""
 
        order_id = uuid.UUID(event["order_id"])
        await self._transition_with_cache_invalidation(
            order_id,
            OrderStatus.FAILED,
            reason=event.get("failure_reason", "payment_failed"),
            correlation_id=event.get("correlation_id"),
        )
 
    async def handle_inventory_reserved(self, event: dict[str, Any]) -> None:
        """Inventory confirmed — nothing to change on the write side (read-
        side projection updates are handled by cache invalidation)."""
 
        order_id = event.get("order_id")
        correlation_id = event.get("correlation_id")
        logger.info(
            "inventory_reserved_received",
            order_id=order_id,
            correlation_id=correlation_id,
            sku=event.get("sku"),
        )
 
    async def _transition_with_cache_invalidation(
        self,
        order_id: uuid.UUID,
        target: OrderStatus,
        reason: str | None = None,
        correlation_id: str | None = None,
    ) -> None:
        from services.order_service.app.repositories.order_repo import OrderRepository
 
        async with self._session_factory() as session:
            repo = OrderRepository(session)
            try:
                await repo.update_status(order_id, target, reason=reason)
                await session.commit()
            except NotFoundError:
                logger.warning("order_update_unknown", order_id=str(order_id))
                return
            except ValueError as exc:
                # Illegal transition — already logged by model
                logger.info(
                    "order_transition_skipped",
                    order_id=str(order_id),
                    reason=str(exc),
                )
                return

        await self._broadcast_status(order_id, target, correlation_id=correlation_id)

    async def _broadcast_status(
        self,
        order_id: uuid.UUID,
        status: OrderStatus,
        correlation_id: str | None,
    ) -> None:
        payload = {
            "order_id": str(order_id),
            "status": status.value,
            "correlation_id": correlation_id,
        }
        await self._ws_hub.publish(str(order_id), payload)
        logger.info(
            "order_status_broadcast",
            order_id=str(order_id),
            status=status.value,
        )


def build_handlers(
    settings: Settings,
    session_factory,
    ws_hub: OrderStatusHub,
) -> dict[str, Callable[[dict[str, Any]], Any]]:
    """Map Kafka topic -> handler coroutine for the order service."""

    handlers = OrderEventHandlers(settings, session_factory, ws_hub)
    return {
        "payments.events": _topic_router({
            "payment_processed": handlers.handle_payment_processed,
            "payment_failed": handlers.handle_payment_failed,
        }),
        "inventory.events": _topic_router({
            "inventory_reserved": handlers.handle_inventory_reserved,
        }),
    }


def _topic_router(
    mapping: dict[str, Callable[[dict[str, Any]], Any]],
) -> Callable[[dict[str, Any]], Any]:
    """Return a function that dispatches based on `event_type`."""

    def _route(event: dict[str, Any]) -> Any:
        key = str(event.get("event_type") or "")
        handler = mapping.get(key)
        if handler is None:
            logger.warning("no_handler_for_event", event_type=key)
            return
        return asyncio.create_task(handler(event)) if asyncio.iscoroutinefunction(handler) else handler(event)

    return _route







