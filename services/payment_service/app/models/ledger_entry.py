"""Double-entry bookkeeping journal.
 
Every movement of money posts exactly two ledger entries — a debit and a
credit — within one transaction. The account balance is never stored
directly; it is always derived as `SUM(credits) - SUM(debits)` per account.
 
This is the write model of the ledger. Reporting models (ClickHouse) get
rebuilt from events.
"""
 
from __future__ import annotations
 
import uuid
from datetime import datetime
from enum import StrEnum
 
from sqlalchemy import ForeignKey, Index, String, Text, func
from sqlalchemy import DateTime
from sqlalchemy.dialects.postgresql import UUID as SQLUUID
from sqlalchemy.orm import Mapped, mapped_column
 
from shared.db.base_model import Base, TimestampMixin, UUIDPkMixin
 
 
class EntryDirection(StrEnum):
    DEBIT = "DEBIT"
    CREDIT = "CREDIT"
 
 
class LedgerAccount(Base, UUIDPkMixin, TimestampMixin):
    """External (customer) or internal (settlement/fee) account."""
 
    __tablename__ = "ledger_accounts"
 
    owner_id: Mapped[str] = mapped_column(String(64), index=True)
    kind: Mapped[str] = mapped_column(
        String(32)  # "customer" | "platform_settlement" | "platform_fees"
    )
    currency: Mapped[str] = mapped_column(String(3))
 
    __table_args__ = (Index("ix_ledger_owner_currency", "owner_id", "currency"),)
 
 
class LedgerTransaction(Base, UUIDPkMixin, TimestampMixin):
    """A journal entry grouping its postings."""
 
    __tablename__ = "ledger_transactions"
 
    # reference = idempotency key (payment id) or external invoice reference
    reference: Mapped[str] = mapped_column(String(64), unique=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True)
    correlation_id: Mapped[str] = mapped_column(String(64), index=True)
    created_by: Mapped[str] = mapped_column(String(64))
 
 
class LedgerEntry(Base, UUIDPkMixin):  # entries are immutable
    """One posting (debit or credit) in a journal transaction."""

    __tablename__ = "ledger_entries"

    transaction_id: Mapped[uuid.UUID] = mapped_column(
        SQLUUID(as_uuid=True),
        ForeignKey("ledger_transactions.id", ondelete="RESTRICT"),
        index=True,
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        SQLUUID(as_uuid=True),
        ForeignKey("ledger_accounts.id", ondelete="RESTRICT"),
        index=True,
    )
    direction: Mapped[EntryDirection] = mapped_column(String(6))
    amount_cents: Mapped[int] = mapped_column()
    currency: Mapped[str] = mapped_column(String(3))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )

    @property
    def signed_amount_cents(self) -> int:
        """Credits positive, debits negative — balance = SUM(signed)."""

        return self.amount_cents if self.direction == EntryDirection.CREDIT else -self.amount_cents









