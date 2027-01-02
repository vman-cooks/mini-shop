"""Entry point — wires FastAPI, Celery and gRPC in one async process.
 
Runs gRPC + HTTP on separate ports; the Celery worker is a separate
process (see Dockerfile.worker).
"""
 
from __future__ import annotations
 
import asyncio
import contextlib
from contextlib import asynccontextmanager
 
import structlog
from fastapi import FastAPI, Response
 
from services.payment_service.app.grpc.server import serve_grpc
from services.payment_service.app.api.v1.payments import router as payments_router
from shared.cache.redis_client import build_redis_client
from shared.core.config import Settings, get_settings
from shared.core.logging import configure_logging
from shared.core.telemetry import init_telemetry
from shared.db.postgres import get_engine, get_session_factory
from shared.kafka.admin import ensure_topics_exist
from shared.middleware.correlation_id import CorrelationIdMiddleware
from shared.middleware.error_handler import register_error_handlers
 
logger = structlog.get_logger(__name__)
 
GRPC_PORT = 50051
 
 
def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings)
    init_telemetry(settings)
 
    app = FastAPI(title="Fintech Payment Service", version="1.0.0")
 
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        settings = get_settings()
        engine = get_engine(settings.postgres_dsn("paymentdb"))
        build_redis_client(settings)
        ensure_topics_exist(settings)
 
        db_session_factory = get_session_factory()
        app.state.db_session_factory = lambda: db_session_factory()
 
        from shared.kafka.producer import EventProducer
 
        event_producer = EventProducer(settings)
        await event_producer.start()
 
        grpc_task = asyncio.create_task(serve_grpc(settings, GRPC_PORT))
        try:
            yield {}
        finally:
            grpc_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await grpc_task
            await event_producer.stop()
            await engine.dispose()
 
    app.router.lifespan_context = lifespan
 
    app.add_middleware(CorrelationIdMiddleware)
    register_error_handlers(app)
    app.include_router(payments_router)
 
    @app.get("/", include_in_schema=False)
    async def root() -> dict:
        return {"service": "payment-service", "status": "ok", "grpc_port": GRPC_PORT}
 
    @app.get("/healthz", include_in_schema=False)
    async def liveness() -> Response:
        return Response(status_code=204)

    @app.get("/readyz", include_in_schema=False)
    async def readiness() -> Response:
        return Response(status_code=204)

    return app


app = create_app()









