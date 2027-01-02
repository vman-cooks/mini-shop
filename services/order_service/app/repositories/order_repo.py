"""Data-access layer for the order aggregate (write side)."""
 
from __future__ import annotations
 
import uuid
from collections.abc import Sequence
 
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload
 
from services.order_service.app.models import Order, OrderItem, OrderStatus
 
 
class OrderRepository:
    """SQLAlchemy-backed persistence for the `Order` aggregate."""
 
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
 
    async def add(self, order: Order, items: Sequence[OrderItem]) -> Order:
        """Persist the aggregate (order + items) in one flush."""
 
        self._session.add(order)
        for item in items:
            item.order_id = order.id
            self._session.add(item)
        await self._session.flush()
        await self._session.refresh(order, attribute_names=["items"])
        return order
 
    async def get(self, order_id: uuid.UUID) -> Order | None:
        """Load by primary key (with items eagerly loaded)."""
 
        stmt = (
            select(Order)
            .options(joinedload(Order.items))
            .where(Order.id == order_id)
        )
        return await self._session.scalar(stmt)
 
    async def get_by_idempotency_key(self, key: str) -> Order | None:
        """Load by idempotency key so callers can dedup retries."""
 
        stmt = (
            select(Order)
            .options(joinedload(Order.items))
            .where(Order.idempotency_key == key)
        )
        return await self._session.scalar(stmt)
 
    async def list_by_customer(
        self,
        customer_id: str,
        *,
        after_id: uuid.UUID | None = None,
        limit: int = 50,
        status: OrderStatus | None = None,
    ) -> tuple[list[Order], uuid.UUID | None]:
        """Cursor-paginated listing keyed by (customer_id, id)."""
 
        stmt = (
            select(Order)
            .options(joinedload(Order.items))
            .where(Order.customer_id == customer_id)
            .order_by(Order.id)
            .limit(limit)
        )
        if status is not None:
            stmt = stmt.where(Order.status == status)
        if after_id is not None:
            stmt = stmt.where(Order.id > after_id)
        result = await self._session.scalars(stmt)
        items = list(result)
        last_key = items[-1].id if len(items) == limit and items else None
        return items, last_key
 
    async def update_status(
        self,
        order_id: uuid.UUID,
        target_status: OrderStatus,
        reason: str | None = None,
    ) -> Order:
        """Transition the aggregate state; raises ValueError on invalid move."""
 
        order = await self.get(order_id)
        if order is None:
            raise LookupError(f"order {order_id} not found")
        order.transition(target_status, reason=reason)
        await self._session.flush()
        return order
 
    async def count_by_status(self) -> dict[OrderStatus, int]:
        stmt = select(Order.status, func.count()).group_by(Order.status)
        rows = await self._session.execute(stmt)
        return {row[0]: row[1] for row in rows}
 









