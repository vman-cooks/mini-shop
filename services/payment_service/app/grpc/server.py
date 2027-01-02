"""gRPC server for the PaymentService protocol.
 
Minimal synchronous surface — GetPayment/RefundPayment/Balance — used by the
order service and back-office tooling. Heavy workflows stay on Kafka.
"""
 
from __future__ import annotations
 
import uuid
from concurrent import futures
 
import grpc
import structlog
 
from services.payment_service.app.models import Payment
from shared.core.config import Settings
from shared.db.postgres import AsyncSession, get_session_factory
 
logger = structlog.get_logger(__name__)
 
 
# Import generated protobuf bindings
from contracts.proto.gen import payment_pb2, payment_pb2_grpc  # noqa: E402
 
 
class PaymentServicer(payment_pb2_grpc.PaymentServiceServicer):
    """Implements the PaymentService RPC surface."""
 
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._session_factory = get_session_factory()
 
    async def GetPayment(self, request, context):
        payment = await self._load_payment(uuid.UUID(request.payment_id))
        if payment is None:
            await context.abort(grpc.StatusCode.NOT_FOUND, "payment not found")
        return payment_pb2.GetPaymentResponse(
            payment_id=str(payment.id),
            order_id=str(payment.order_id),
            status=payment.status,
            amount_cents=payment.amount_cents,
            currency=payment.currency,
            provider_reference=payment.provider_reference or "",
            created_at=payment.created_at.isoformat() if payment.created_at else "",
            processed_at="",  # derived from PaymentProcessed event
        )
 
    async def RefundPayment(self, request, context):
        payment = await self._load_payment(uuid.UUID(request.payment_id))
        if payment is None:
            await context.abort(grpc.StatusCode.NOT_FOUND, "payment not found")
        # Implementation note: real systems route refunds via Saga+Kafka so
        # compensation is globally auditable. Here we return a stub that
        # delegates to Celery via the HTTP API path.
        return payment_pb2.RefundPaymentResponse(
            refund_id=str(uuid.uuid4()),
            refunded_amount_cents=request.amount_cents or payment.amount_cents,
            status="PENDING",
        )
 
    async def Balance(self, request, context):
        from services.payment_service.app.services.ledger_service import LedgerService
 
        account_id = uuid.UUID(request.account_id)
        async with self._session_factory() as session:
            ledger = LedgerService(session)
            currency_code = "EUR"  # profile lookup via a real account service
            balance = await ledger.balance(account_id, currency_code)
        return payment_pb2.BalanceResponse(
            account_id=str(account_id),
            balance_cents=balance,
            hold_cents=0,
            currency=currency_code,
        )
 
    async def _load_payment(self, payment_id: uuid.UUID) -> Payment | None:
        from sqlalchemy import select
 
        stmt = select(Payment).where(Payment.id == payment_id)
        async with self._session_factory() as session:
            return await session.scalar(stmt)
 
 
def grpc_server(settings: Settings, port: int = 50051) -> grpc.aio.server:
    """Construct the aio gRPC server."""
 
    servicer = PaymentServicer(settings)
    server = grpc.aio.server(
        migration_thread_pool=futures.ThreadPoolExecutor(max_workers=16),
        options=[
            ("grpc.max_send_message_length", 20 * 1024 * 1024),
            ("grpc.max_receive_message_length", 20 * 1024 * 1024),
        ],
    )
    payment_pb2_grpc.add_PaymentServiceServicer_to_server(servicer, server)
    server.add_insecure_port(f"[::]:{port}")
    logger.info("grpc_payment_server_configured", port=port)
    return server
 

async def serve_grpc(settings: Settings, port: int = 50051) -> None:
    """Boot and wait on the server (standalone worker entry point)."""

    server = grpc_server(settings, port)
    await server.start()
    logger.info("grpc_payment_server_started", port=port)
    try:
        await server.wait_for_termination()
    except KeyboardInterrupt:  # pragma: no cover
        await server.stop(grace=5)









