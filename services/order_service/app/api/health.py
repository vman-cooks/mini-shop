"""Kubernetes-style liveness & readiness probes."""
 
from __future__ import annotations
 
import structlog
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
 
from shared.schemas.responses import HealthResponse, ReadyComponent, ReadyResponse
 
logger = structlog.get_logger(__name__)
 
router = APIRouter(tags=["health"])
 
 
@router.get("/health/live", response_model=HealthResponse)
async def liveness() -> HealthResponse:
    """Process is alive (no dependency checks — trivially cheap)."""
 
    return HealthResponse()
 
 
@router.get("/health/ready", response_model=ReadyResponse)
async def readiness(request: Request) -> ReadyResponse | JSONResponse:
    """Ready only when all hard dependencies respond."""
 
    components: dict[str, ReadyComponent] = {}
 
    # --- Postgres ---
    try:
        engine = request.app.state.engine
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        components["postgres"] = ReadyComponent(ok=True, detail="connected")
    except Exception as exc:  # noqa: BLE001
        components["postgres"] = ReadyComponent(ok=False, detail=str(exc))
 
    # --- Redis ---
    try:
        redis = request.app.state.redis
        pong = await redis.ping()
        components["redis"] = ReadyComponent(ok=bool(pong), detail="pong")
    except Exception as exc:  # noqa: BLE001
        components["redis"] = ReadyComponent(ok=False, detail=str(exc))
 
    # --- Kafka (via producer metadata fetch attempt) ---
    try:
        producer = request.app.state.kafka_producer
        if producer._producer is not None:
            components["kafka"] = ReadyComponent(ok=True, detail="producer_started")
        else:
            components["kafka"] = ReadyComponent(ok=False, detail="not_started")
    except Exception as exc:  # noqa: BLE001
        components["kafka"] = ReadyComponent(ok=False, detail=str(exc))
 
    ready = all(component.ok for component in components.values())
    body = ReadyResponse(ready=ready, components=components).model_dump()
    if not ready:
        return JSONResponse(status_code=503, content=body)
    return ReadyResponse(ready=True, components=components)
 
 
 
 
 






