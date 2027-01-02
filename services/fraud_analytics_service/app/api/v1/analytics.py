"""FastAPI-facing analytics endpoints for the fraud service."""
 
from __future__ import annotations
 
import uuid
from typing import Any
 
import structlog
from fastapi import APIRouter, Depends
from pydantic import BaseModel
 
from services.fraud_analytics_service.app.engine.anomaly_scorer import AnomalyScorer
from services.fraud_analytics_service.app.engine.rules_engine import RulesEngine
from services.fraud_analytics_service.app.services.clickhouse_sink import ClickHouseSink
from shared.core.config import Settings, get_settings
 
logger = structlog.get_logger(__name__)
 
router = APIRouter(prefix="/api/v1/analytics", tags=["analytics"])
 
 
class FraudScoreResponse(BaseModel):
    order_id: str
    risk_score: int
    rule_hits: list[dict[str, Any]]
 
 
class CustomerStatsResponse(BaseModel):
    customer_id: str
    mean_amount_cents: float
    payments_seen: int
    stdev_cents: float
 
 
async def _get_engine(settings: Settings = Depends(get_settings)) -> RulesEngine:
    return RulesEngine(settings)
 
 
async def _get_scorer(settings: Settings = Depends(get_settings)) -> AnomalyScorer:
    return AnomalyScorer(settings)
 

@router.post("/score", response_model=FraudScoreResponse)
async def score_event(
    event: dict,
    engine: RulesEngine = Depends(_get_engine),
    scorer: AnomalyScorer = Depends(_get_scorer),
) -> FraudScoreResponse:
    """On-demand risk scoring (used by integration tests)."""

    risk, hits = await engine.evaluate(event)
    anomaly = await scorer.score(event)
    combined = min(100, risk + anomaly)
    return FraudScoreResponse(
        order_id=str(event.get("order_id")),
        risk_score=combined,
        rule_hits=[{"rule": h.rule, "score": h.score, "detail": h.detail} for h in hits],
    )


@router.get("/fraud-alerts")
async def recent_alerts(
    limit: int = 50,
    sink: ClickHouseSink = Depends(lambda: ClickHouseSink(get_settings())),
) -> dict:
    rows = await sink.recent_alerts(limit=limit)
    return {"items": rows}


@router.get("/customer_stats/{customer_id}", response_model=CustomerStatsResponse)
async def customer_stats(
    customer_id: str,
    scorer: AnomalyScorer = Depends(_get_scorer),
) -> CustomerStatsResponse:
    key = AnomalyScorer.KEY.format(customer=customer_id)
    raw = await scorer._redis.hgetall(key)
    if not raw:
        return CustomerStatsResponse(
            customer_id=customer_id,
            mean_amount_cents=0.0,
            payments_seen=0,
            stdev_cents=0.0,
        )
    n = int(raw["n"])
    mean = float(raw["mean"])
    stdev = (float(raw["m2"]) / (n - 1)) ** 0.5 if n >= 2 else 0.0
    return CustomerStatsResponse(
        customer_id=customer_id,
        mean_amount_cents=mean,
        payments_seen=n,
        stdev_cents=stdev,
    )







