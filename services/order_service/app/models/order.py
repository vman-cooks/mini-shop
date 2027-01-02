"""Order aggregate — write-side domain entity (CQRS).
 
The read side is a denormalised view maintained by the query service.
"""
 
from __future__ import annotations
 
from enum import StrEnum
 
from sqlalchemy import Enum as SAEnum
from sqlalchemy import Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
 
from shared.db.base_model import Base, TimestampMixin, UUIDPkMixin
 
 
class OrderStatus(StrEnum):
    """Order lifecycle.
 
    PENDING -> VALIDATED -> PAID -> FULFILLED
         \-> FAILED/CANCELLED (from PENDING or VALIDATED)
    """
 
    PENDING = "PENDING"
    VALIDATED = "VALIDATED"
    PAID = "PAID"
    FULFILLED = "FULFILLED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
 
 
_ALLOWED_TRANSITIONS: dict[OrderStatus, set[OrderStatus]] = {
    OrderStatus.PENDING: {OrderStatus.VALIDATED, OrderStatus.FAILED, OrderStatus.CANCELLED},
    OrderStatus.VALIDATED: {OrderStatus.PAID, OrderStatus.FAILED, OrderStatus.CANCELLED},
    OrderStatus.PAID: {OrderStatus.FULFILLED, OrderStatus.FAILED},
    OrderStatus.FULFILLED: set(),
    OrderStatus.FAILED: set(),
    OrderStatus.CANCELLED: set(),
}
 
 
class Order(Base, UUIDPkMixin, TimestampMixin):
    __tablename__ = "orders"
 
    customer_id: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[OrderStatus] = mapped_column(
        SAEnum(OrderStatus, name="order_status"),
        default=OrderStatus.PENDING,
        index=True,
    )
    total_amount_cents: Mapped[int] = mapped_column()
    currency: Mapped[str] = mapped_column(String(3), default="EUR")
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True)
    correlation_id: Mapped[str] = mapped_column(String(64), index=True)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
 
    items: Mapped[list["OrderItem"]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
 
    __table_args__ = (Index("ix_orders_customer_status", "customer_id", "status"),)
 
    def transition(self, target: OrderStatus, reason: str | None = None) -> None:
        """Validate + apply a state transition.
 
        Raises:
            ValueError: on illegal transition.
        """
        if target not in _ALLOWED_TRANSITIONS.get(self.status, set()):
            raise ValueError(f"{self.status} -> {target} not allowed")
        self.status = target
        if reason:
            self.failure_reason = reason
 
 






