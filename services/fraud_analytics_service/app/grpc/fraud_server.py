"""gRPC server for FraudService.
 
Synchronous risk-gating — the payment service calls CheckPayment before
capture when the synchronous path is preferred over the Kafka alert flow.
"""
 
from __future__ import annotations
 
from concurrent import futures
 
import grpc
import structlog
 
# Load generated stubs - run `make proto-gen` first
from contracts.proto.gen import fraud_pb2, fraud_pb2_grpc
from services.fraud_analytics_service.app.engine.anomaly_scorer import AnomalyScorer
from services.fraud_analytics_service.app.engine.rules_engine import RulesEngine
from shared.core.config import Settings
 
logger = structlog.get_logger(__name__)
 
 
class FraudServicer(fraud_pb2_grpc.FraudServiceServicer):
    def __init__(self, settings: Settings) -> None:
        self._rules = RulesEngine(settings)
        self._scorer = AnomalyScorer(settings)
 
    async def CheckPayment(self, request, context):
        try:
            event = {
                "payment_id": request.payment_id,
                "order_id": request.order_id,
                "customer_id": request.customer_id,
                "amount_cents": request.amount_cents,
                "currency": request.currency,
                "ip": request.ip_address,
            }
            risk, hits = await self._rules.evaluate(event)
            anomaly = await self._scorer.score(event)
            score = min(100, risk + anomaly)
            decision = fraud_pb2.Decision.BLOCK if score >= 70 else fraud_pb2.Decision.ALLOW
            return fraud_pb2.CheckPaymentResponse(
                decision=decision,
                risk_score=score,
                hits=[
                    fraud_pb2.RuleHit(rule=h.rule, score=h.score, detail=h.detail)
                    for h in hits
                ],
            )
        except Exception as exc:  # noqa: BLE001
            logger.exception("fraud_check_failed", error=str(exc))
            await context.abort(grpc.StatusCode.INTERNAL, "scoring error")
 
 
async def serve_grpc(settings: Settings, port: int = 50052) -> None:
    servicer = FraudServicer(settings)
    server = grpc.aio.server(
        migration_thread_pool=futures.ThreadPoolExecutor(max_workers=8),
    )
    fraud_pb2_grpc.add_FraudServiceServicer_to_server(servicer, server)
    server.add_insecure_port(f"[::]:{port}")
    await server.start()
    logger.info("fraud_grpc_started", port=port)
    await server.wait_for_termination()
 
 
 
 
 
 
 
 
 
 