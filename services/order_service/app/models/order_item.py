"""Order line-item model."""
 
from __future__ import annotations
 
import uuid
 
from sqlalchemy import UUID as SQLUUID
from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship
 
from shared.db.base_model import Base, TimestampMixin, UUIDPkMixin
 
 
class OrderItem(Base, UUIDPkMixin, TimestampMixin):
    __tablename__ = "order_items"
 
    order_id: Mapped[uuid.UUID] = mapped_column(
        SQLUUID(as_uuid=True),
        ForeignKey("orders.id", ondelete="CASCADE"),
        index=True,
    )
    sku: Mapped[str] = mapped_column(String(64), index=True)
    name: Mapped[str] = mapped_column(String(256))
    quantity: Mapped[int] = mapped_column(Integer)
    unit_price_cents: Mapped[int] = mapped_column(Integer)
 
    order: Mapped["Order"] = relationship(back_populates="items")
 
    @property
    def total_cents(self) -> int:
        return self.quantity * self.unit_price_cents
 
 
 
 
 
 
 
 
 
 