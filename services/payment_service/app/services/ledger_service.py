"""Double-entry ledger service — authoritative money movement journal."""
 
from __future__ import annotations
 
import uuid
from dataclasses import dataclass
 
import structlog
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession
 
from services.payment_service.app.models import (
    EntryDirection,
    LedgerAccount,
    LedgerEntry,
    LedgerTransaction,
)
 
logger = structlog.get_logger(__name__)
 
 
@dataclass
class PostingResult:
    """Outcome of journal posting."""
 
    transaction_id: uuid.UUID
    ok: bool = True
 
 
class LedgerService:
    """Post double-entry journals and derive balances."""
 
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
 
    async def post_payment_funds(
        self,
        *,
        payment_id: uuid.UUID,
        customer_id: str,
        amount_cents: int,
        currency: str,
        correlation_id: str,
    ) -> PostingResult:
        """Post: debit platform revenue account, credit customer settlement."""
 
        customer_account = await self._get_or_create_account(
            owner_id=customer_id, kind="customer", currency=currency
        )
        revenue_account = await self._get_or_create_account(
            owner_id="platform", kind="platform_settlement", currency=currency
        )
 
        tx = LedgerTransaction(
            id=uuid.uuid4(),
            reference=str(payment_id),
            description="payment capture",
            idempotency_key=f"payment:{payment_id}",
            correlation_id=correlation_id,
            created_by="payment-service",
        )
        self._session.add(tx)
 
        debit = LedgerEntry(
            id=uuid.uuid4(),
            transaction_id=tx.id,
            account_id=revenue_account.id,
            direction=EntryDirection.DEBIT.value,
            amount_cents=amount_cents,
            currency=currency,
        )
        credit = LedgerEntry(
            id=uuid.uuid4(),
            transaction_id=tx.id,
            account_id=customer_account.id,
            direction=EntryDirection.CREDIT.value,
            amount_cents=amount_cents,
            currency=currency,
        )
        self._session.add(debit)
        self._session.add(credit)
        await self._session.flush()
        logger.info(
            "ledger_posting",
            tx_id=str(tx.id),
            payment_id=str(payment_id),
            amount=amount_cents,
        )
        return PostingResult(transaction_id=tx.id)
 
    async def balance(self, account_id: uuid.UUID, currency: str) -> int:
        """Compute the current balance (credits - debits)."""
 
        stmt = select(
            func.coalesce(
                func.sum(
                    case(
                        (
                            LedgerEntry.direction == EntryDirection.CREDIT.value,
                            LedgerEntry.amount_cents,
                        ),
                        else_=-LedgerEntry.amount_cents,
                    )
                ),
                0,
            )
        ).where(
            LedgerEntry.account_id == account_id,
            LedgerEntry.currency == currency,
        )
        result = await self._session.scalar(stmt)
        return int(result or 0)

    async def _get_or_create_account(
        self,
        *,
        owner_id: str,
        kind: str,
        currency: str,
    ) -> LedgerAccount:
        stmt = select(LedgerAccount).where(
            LedgerAccount.owner_id == owner_id,
            LedgerAccount.kind == kind,
            LedgerAccount.currency == currency,
        )
        account = await self._session.scalar(stmt)
        if account is not None:
            return account
        account = LedgerAccount(id=uuid.uuid4(), owner_id=owner_id, kind=kind, currency=currency)
        self._session.add(account)
        await self._session.flush()
        return account






