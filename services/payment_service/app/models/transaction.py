"""Payment aggregate — authoritative state for a captured charge.
 
Events published for payment.state transitions are modeled as
functional event sourcing rows: the state is rebuilt from events;
this table is the snapshot/denormalised read cache.
"""
 
from __future__ import annotations
 
import uuid
from datetime import datetime
from enum import StrEnum
 
from sqlalchemy import Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column
 
from shared.db.base_model import Base, TimestampMixin, UUIDPkMixin
 
 
class PaymentState(StrEnum):
    PENDING = "PENDING"
    AUTHORISED = "AUTHORISED"
    CAPTURED = "CAPTURED"
    FAILED = "FAILED"
    REFUNDED = "REFUNDED"
    PARTIALLY_REFUNDED = "PARTIALLY_REFUNDED"
 
 
class Payment(Base, UUIDPkMixin, TimestampMixin):
    __tablename__ = "payments"
 
    order_id: Mapped[uuid.UUID] = mapped_column(index=True)
    customer_id: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[PaymentState] = mapped_column(String(24), default=PaymentState.PENDING)
    amount_cents: Mapped[int] = mapped_column()
    currency: Mapped[str] = mapped_column(String(3), default="EUR")
    provider_reference: Mapped[str | None] = mapped_column(String(128), index=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True)
    correlation_id: Mapped[str] = mapped_column(String(64), index=True)
    failure_reason: Mapped[str | None] = mapped_column(Text)
 
    def transition(self, target: PaymentState, reason: str | None = None) -> None:
        """Apply a state transition."""
 
        allowed = _ALLOWED_TRANSITIONS.get(self.status, set())
        if target not in allowed:
            raise ValueError(f"{self.status} -> {target} invalid")
        self.status = target
        if reason:
            self.failure_reason = reason
 
 
_ALLOWED_TRANSITIONS = {
    PaymentState.PENDING: {PaymentState.AUTHORISED, PaymentState.FAILED},
    PaymentState.AUTHORISED: {PaymentState.CAPTURED, PaymentState.FAILED},
    PaymentState.CAPTURED: {PaymentState.REFUNDED, PaymentState.PARTIALLY_REFUNDED},
    PaymentState.PARTIALLY_REFUNDED: set(),
    PaymentState.REFUNDED: set(),
    PaymentState.FAILED: set(),
}
 
 
 
 





