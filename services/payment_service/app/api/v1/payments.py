"""REST API — payment endpoints."""
 
from __future__ import annotations
 
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from services.payment_service.app.models import Payment
from services.payment_service.app.services.payment_processor import (
    GatewayResult,
    PaymentGateway,
    PaymentProcessor,
)
from sqlalchemy import select
from shared.core.config import Settings, get_settings
from shared.db.postgres import get_session_factory

router = APIRouter(prefix="/api/v1/payments", tags=["payments"])


# ---- Demo gateway adapter -----------------------------------------------------


class DemoGateway:
    """Always-successful stub gateway used in local development/tests."""

    async def capture(
        self,
        *,
        amount_cents: int,
        currency: str,
        customer_id: str,
        reference: str,
    ) -> GatewayResult:
        return GatewayResult(
            success=True,
            provider_reference=f"demo-{reference[:24]}",
        )


# ---- payloads ---------------------------------------------------------------


class CapturePaymentRequest(BaseModel):
    order_id: str
    customer_id: str
    amount_cents: int
    currency: str = "EUR"
    idempotency_key: str
    correlation_id: str


class PaymentResponse(BaseModel):
    payment_id: str
    order_id: str
    status: str
    provider_reference: str


class PaymentDetailResponse(BaseModel):
    payment_id: str
    order_id: str
    status: str
    amount_cents: int
    currency: str
    provider_reference: str
    failure_reason: str | None


# ---- routes ------------------------------------------------------------------


def _get_processor(settings: Settings = Depends(get_settings)) -> PaymentProcessor:
    session_factory = get_session_factory()
    # Presentation layer: run in request-scoped session via dependency
    session = session_factory()
    return PaymentProcessor(gateway=DemoGateway(), session=session)


@router.post(
    "",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=PaymentResponse,
)
async def capture_payment(
    payload: CapturePaymentRequest,
    processor: PaymentProcessor = Depends(_get_processor),
) -> PaymentResponse:
    """Capture funds for an order (webhook alternative to Kafka)."""

    payment = await processor.process_order_created(
        {
            "order_id": payload.order_id,
            "customer_id": payload.customer_id,
            "total_amount_cents": payload.amount_cents,
            "currency": payload.currency,
            "correlation_id": payload.correlation_id,
        }
    )
    return PaymentResponse(
        payment_id=str(payment.id),
        order_id=str(payment.order_id),
        status=payment.status,
        provider_reference=payment.provider_reference or "",
    )


@router.get("/{payment_id}", response_model=PaymentDetailResponse)
async def get_payment(payment_id: uuid.UUID) -> PaymentDetailResponse:
    """Fetch one payment (read model / projected state)."""

    async with session_factory() as session:
        payment = await session.scalar(
            select(Payment).where(Payment.id == payment_id)
        )
    if payment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail="payment not found")
    return PaymentDetailResponse(
        payment_id=str(payment.id),
        order_id=str(payment.order_id),
        status=payment.status,
        amount_cents=payment.amount_cents,
        currency=payment.currency,
        provider_reference=payment.provider_reference or "",
        failure_reason=payment.failure_reason,
    )

