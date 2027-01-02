"""Fraud & Analytics service entry point (FastAPI).
 
Runs the stream processor in-process alongside the FastAPI layer so a
single container exposes both HTTP and Kafka workload.
"""
 
from __future__ import annotations
 
import asyncio
import contextlib
from contextlib import asynccontextmanager
 
import structlog
from fastapi import FastAPI, Response
 
from services.fraud_analytics_service.app.api.v1.analytics import router as analytics_router
from services.fraud_analytics_service.app.workers.stream_processor import run_stream
from shared.core.config import get_settings
from shared.core.logging import configure_logging
from shared.core.telemetry import init_telemetry
from shared.middleware.correlation_id import CorrelationIdMiddleware
from shared.middleware.error_handler import register_error_handlers
 
logger = structlog.get_logger(__name__)
 
 
def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings)
    init_telemetry(settings)
 
    app = FastAPI(title="Fintech Fraud & Analytics Service", version="1.0.0")
 
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        stream_task = asyncio.create_task(run_stream(settings))
        try:
            yield {}
        finally:
            stream_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await stream_task
 
    app.router.lifespan_context = lifespan
    app.add_middleware(CorrelationIdMiddleware)
    register_error_handlers(app)
    app.include_router(analytics_router)
 
    @app.get("/", include_in_schema=False)
    async def root() -> dict:
        return {"service": "fraud-service", "status": "ok"}
 
    @app.get("/healthz", include_in_schema=False)
    async def liveliness() -> Response:
        return Response(status_code=204)
 
    return app
 
 
app = create_app()
 
 






