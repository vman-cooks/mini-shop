"""CQRS read-side query service.
 
Talks to a denormalised, materialised view optimized for listing/search,
backed by Redis caching with short TTLs.
"""
 
from __future__ import annotations
 
import json
import uuid
from typing import Any
 
import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
 
from services.order_service.app.models import Order
from services.order_service.app.repositories.order_repo import OrderRepository
from shared.cache.redis_client import build_redis_client
from shared.core.config import Settings
 
logger = structlog.get_logger(__name__)
 
CACHE_PREFIX = "order-read:"
CACHE_TTL_SECONDS = 30
 
 
class OrderQueryService:
    def __init__(self, repo: OrderRepository, settings: Settings) -> None:
        self._repo = repo
        self._settings = settings
        self._redis = build_redis_client(settings)
 
    async def get_order_view(self, order_id: uuid.UUID) -> dict | None:
        """Return the denormalised customer-facing order view."""
 
        cache_key = f"{CACHE_PREFIX}{order_id}"
        cached = await self._redis.get(cache_key)
        if cached is not None:
            return json.loads(cached)
 
        order = await self._repo.get(order_id)
        if order is None:
            return None
 
        view = _order_to_view(order)
        await self._redis.setex(cache_key, CACHE_TTL_SECONDS, json.dumps(view))
        return view
 
    async def invalidate(self, order_id: uuid.UUID) -> None:
        """Drop the cached projection (called by event consumers)."""
 
        await self._redis.delete(f"{CACHE_PREFIX}{order_id}")
 
    async def list_orders(
        self,
        customer_id: str,
        *,
        limit: int = 50,
        cursor: str | None = None,
        status: str | None = None,
    ) -> dict:
        """Cursor-paginated listing with cache-friendly encoding."""
 
        after_id = _decode_cursor(cursor)
        orders, last_key = await self._repo.list_by_customer(
            customer_id,
            after_id=after_id,
            limit=limit,
            status=None if status is None else _to_status(status),
        )
        return {
            "items": [_order_to_view(order) for order in orders],
            "next_cursor": _encode_cursor(last_key) if last_key else None,
        }

    async def stats_by_status(self) -> dict[str, int]:
        counts = await self._repo.count_by_status()
        return {status.value: count for status, count in counts.items()}


def _decode_cursor(cursor: str | None) -> uuid.UUID | None:
    from shared.schemas.pagination import decode_cursor

    if cursor is None:
        return None
    try:
        raw = decode_cursor(cursor)
        return uuid.UUID(raw)
    except (ValueError, TypeError) as exc:
        logger.warning("bad_cursor", cursor=cursor[:20], error=str(exc))
        return None


def _encode_cursor(last_key: uuid.UUID | None) -> str | None:
    from shared.schemas.pagination import encode_cursor

    if last_key is None:
        return None
    return encode_cursor(str(last_key))


def _to_status(status: str):
    from services.order_service.app.models import OrderStatus

    try:
        return OrderStatus(status.upper())
    except ValueError:
        logger.info("unknown_status_filter", value=status)
        return None


def _order_to_view(order: Order) -> dict[str, Any]:
    return {
        "id": str(order.id),
        "customer_id": order.customer_id,
        "status": order.status.value,
        "total_amount_cents": order.total_amount_cents,
        "currency": order.currency,
        "correlation_id": order.correlation_id,
        "items": [
            {
                "sku": item.sku,
                "name": item.name,
                "quantity": item.quantity,
                "unit_price_cents": item.unit_price_cents,
                "total_cents": item.quantity * item.unit_price_cents,
            }
            for item in order.items
        ],
        "created_at": order.created_at.isoformat() if order.created_at else None,
    }








