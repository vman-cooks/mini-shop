"""Long-running stream processor — Kafka to ClickHouse/Elasticsearch bridge."""
 
from __future__ import annotations
 
import asyncio
import uuid
from datetime import UTC, datetime
 
import structlog
 
from services.fraud_analytics_service.app.engine.anomaly_scorer import AnomalyScorer
from services.fraud_analytics_service.app.engine.rules_engine import RulesEngine
from services.fraud_analytics_service.app.services.clickhouse_sink import ClickHouseSink
from services.fraud_analytics_service.app.services.elastic_indexer import ElasticIndexer
from shared.core.config import Settings, get_settings
from shared.kafka.consumer import EventConsumer
 
logger = structlog.get_logger(__name__)
 
 
class FraudStreamProcessor:
    """Consumes payment events; evaluates fraud policy; emits analytics sinks."""
 
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._rules = RulesEngine(settings)
        self._scorer = AnomalyScorer(settings)
        self._sink = ClickHouseSink(settings)
        self._indexer = ElasticIndexer(settings)
        self._connected = False
 
    async def _ensure_connected(self) -> None:
        if not self._connected:
            await self._sink.connect()
            await self._indexer.connect()
            self._connected = True
 
    async def handle_payment_event(self, event: dict) -> None:
        await self._ensure_connected()
        risk, hits = await self._rules.evaluate(event)
        anomaly = await self._scorer.score(event)
        score = min(100, risk + anomaly)
 
        record = {
            "event_id": event.get("event_id") or str(uuid.uuid4()),
            "payment_id": event.get("payment_id", ""),
            "order_id": event.get("order_id", ""),
            "customer_id": event["customer_id"],
            "amount_cents": int(event.get("amount_cents", 0)),
            "currency": event.get("currency", "EUR"),
            "risk_score": score,
            "rule_hits": ",".join(h.rule for h in hits),
            "processed_at": datetime.now(UTC).isoformat(),
        }
        await self._sink.add(record)
        await self._indexer.index_payment(record["payment_id"], record)
        logger.info(
            "payment_streamed",
            payment=record["payment_id"],
            risk_score=record["risk_score"],
        )
 
    async def close(self) -> None:
        await self._sink.close()
 
 
async def run_stream(settings: Settings) -> None:
    processor = FraudStreamProcessor(settings)
    consumer = EventConsumer(settings)
    consumer.register_handler("payments.events", processor.handle_payment_event)
    async for topic, event in consumer.consume():
        await processor.handle_payment_event(event)
 
 
def main() -> None:
    asyncio.run(run_stream(get_settings()))
 

if __name__ == "__main__":
    main()







