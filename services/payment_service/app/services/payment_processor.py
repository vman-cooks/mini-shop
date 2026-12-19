"""Payment processor — saga participant + idempotency.
 
Received `OrderCreated` -> rules captures against a (stubbed) PSP gateway
and emits `PaymentProcessed` / `PaymentFailed` over the outbox.
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime
from typing import Protocol

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from services.payment_service.app.models import Payment, PaymentState
from shared.core.exceptions import IdempotencyConflictError
from shared.db.outbox import build_outbox_event, insert_outbox

logger = structlog.get_logger(__name__)


class PaymentGateway(Protocol):
    """Port for the real PSP. Production wires Adyen/Stripe/etc."""

    async def capture(
        self,
        *,
        amount_cents: int,
        currency: str,
        customer_id: str,
        reference: str,
    ) -> "GatewayResult":  # pragma: no cover — implemented elsewhere
        ...


class GatewayResult:
    def __init__(
        self,
        *,
        success: bool,
        provider_reference: str,
        failure_reason: str | None = None,
    ) -> None:
        self.success = success
        self.provider_reference = provider_reference
        self.failure_reason = failure_reason


class PaymentProcessor:
    """Execute a payment and emit the corresponding outbox event(s)."""

    def __init__(
        self,
        session: AsyncSession,
        gateway: PaymentGateway,
    ) -> None:
        self._session = session
        self._gateway = gateway

    async def process_order_created(self, event: dict) -> Payment:
        """Saga hook: payment attempt for a freshly created order."""

        order_id = uuid.UUID(event["order_id"])
        customer_id = event["customer_id"]
        amount = int(event["total_amount_cents"])
        currency = event["currency"]
        correlation = event["correlation_id"]
        idempotency_key = _derive_idempotency_key(order_id, amount, currency)

        payment = await self._get_by_key(idempotency_key)
        if payment is not None:
            logger.info("payment_replayed", payment_id=str(payment.id))
            return payment

        payment = Payment(
            id=uuid.uuid4(),
            order_id=order_id,
            customer_id=customer_id,
            status=PaymentState.PENDING,
            amount_cents=amount,
            currency=currency,
            idempotency_key=idempotency_key,
            correlation_id=correlation,
        )
        try:
            self._session.add(payment)
            await self._session.flush()
        except Exception as exc:  # noqa: BLE001
            # Unique constraint hit on a racing insert — reload the winner.
            await self._session.rollback()
            payment = await self._get_by_key(idempotency_key)
            if payment is None:
                raise IdempotencyConflictError(
                    f"idempotency key {idempotency_key} clash"
                ) from exc
            logger.info("payment_race_won_by_other", key=idempotency_key)
            return payment

        await self._run_capture(payment)
        return payment

    async def _run_capture(self, payment: Payment) -> None:
        try:
            result = await self._gateway.capture(
                amount_cents=payment.amount_cents,
                currency=payment.currency,
                customer_id=payment.customer_id,
                reference=str(payment.order_id),
            )
        except Exception as exc:  # noqa: BLE001
            logger.exception("gateway_error", payment_id=str(payment.id))
            payment.transition(PaymentState.FAILED, reason=f"gateway_error:{exc}")
            await self._emit_payment_failed(payment)
            return

        if result.success:
            payment.provider_reference = result.provider_reference
            payment.transition(PaymentState.CAPTURED)
            await self._emit_payment_processed(payment)
        else:
            payment.transition(
                PaymentState.FAILED,
                reason=result.failure_reason or "provider_declined",
            )
            await self._emit_payment_failed(payment)

    async def _get_by_key(self, key: str) -> Payment | None:
        from sqlalchemy import select

        stmt = select(Payment).where(Payment.idempotency_key == key)
        result = await self._session.scalars(stmt)
        return result.one_or_none()

    async def _emit_payment_processed(self, payment: Payment) -> None:
        await insert_outbox(
            self._session,
            build_outbox_event(
                aggregate_type="PAYMENT",
                aggregate_id=payment.id,
                event_type="PAYMENT_PROCESSED",
                event_version=1,
                topic="payments.events",
                schema_name="payment_processed",
                trace_id=payment.correlation_id,
                payload={
                    "event_id": str(uuid.uuid4()),
                    "payment_id": str(payment.id),
                    "order_id": str(payment.order_id),
                    "customer_id": payment.customer_id,
                    "correlation_id": payment.correlation_id,
                    "amount_cents": payment.amount_cents,
                    "currency": payment.currency,
                    "provider_reference": payment.provider_reference,
                    "processed_at": datetime.now(UTC).isoformat(),
                },
            ),
        )

    async def _emit_payment_failed(self, payment: Payment) -> None:
        await insert_outbox(
            self._session,
            build_outbox_event(
                aggregate_type="PAYMENT",
                aggregate_id=payment.id,
                event_type="PAYMENT_FAILED",
                event_version=1,
                topic="payments.events",
                schema_name="payment_failed",
                trace_id=payment.correlation_id,
                payload={
                    "event_id": str(uuid.uuid4()),
                    "payment_id": str(payment.id),
                    "order_id": str(payment.order_id),
                    "customer_id": payment.customer_id,
                    "correlation_id": payment.correlation_id,
                    "amount_cents": payment.amount_cents,
                    "currency": payment.currency,
                    "failure_reason": payment.failure_reason or "unknown",
                    "occurred_at": datetime.now(UTC).isoformat(),
                },
            ),
        )


def _derive_idempotency_key(order_id: uuid.UUID, amount: int, currency: str) -> str:
    """Deterministic key for no-nonsense replay protection."""

    raw = f"{order_id}:{amount}:{currency}"
    return hashlib.sha256(raw.encode()).hexdigest()

