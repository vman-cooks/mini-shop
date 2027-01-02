"""Order Service entry point (FastAPI).
 
Wires:
  * Lifespan (PG engine, Redis, Kafka producer, outbox relay, event consumer)
  * Middleware (correlation-id, metrics)
  * Error handlers
  * REST API v1, GraphQL, WebSockets, health probes, Prometheus metrics
"""
 
from __future__ import annotations
 
import asyncio
import contextlib
from contextlib import asynccontextmanager
from typing import AsyncIterator
 
import structlog
from fastapi import FastAPI, Request
from prometheus_client import generate_latest
from strawberry.fastapi import GraphQLRouter
 
from services.order_service.app.api.graphql.schema import schema as graphql_schema
from services.order_service.app.api.health import router as health_router
from services.order_service.app.api.v1.orders import router as orders_router
from services.order_service.app.api.v1.websockets import (
    hub as ws_hub,
    router as ws_router,
)
from services.order_service.app.services.outbox_worker import OutboxRelayWorker
from services.order_service.app.workers import kafka_handlers
from shared.cache.redis_client import build_redis_client
from shared.core.config import Settings, get_settings
from shared.core.logging import configure_logging
from shared.core.telemetry import PromMetrics, init_telemetry
from shared.db.postgres import get_engine, get_session_factory
from shared.kafka.admin import ensure_topics_exist
from shared.kafka.consumer import EventConsumer
from shared.middleware.correlation_id import CorrelationIdMiddleware
from shared.middleware.error_handler import register_error_handlers
from shared.middleware.metrics import MetricsMiddleware
 
logger = structlog.get_logger(__name__)
 
 
def create_app(settings: Settings | None = None) -> FastAPI:
    """Factory for dependency-injection-friendly webapp."""
 
    settings = settings or get_settings()
    configure_logging(settings)
    init_telemetry(settings)
 
    app = FastAPI(
        title="Fintech Order Service",
        version="1.0.0",
    )
 
    # ----- metrics -----
    metrics = PromMetrics()
    metrics.bind_service(settings.service_name)
    app.state.metrics = metrics
 
    # ----- startup / shutdown -----
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[dict[str, object]]:
        # Postgres
        engine = get_engine(
            settings.postgres_dsn(),
            pool_size=settings.postgres_pool_size,
            max_overflow=settings.postgres_max_overflow,
        )
        session_factory = get_session_factory()
 
        # Redis
        redis_client = build_redis_client(settings)
 
        # Kafka topics + producer
        ensure_topics_exist(settings)
        from shared.kafka.producer import EventProducer
 
        kafka_producer = EventProducer(settings)
        await kafka_producer.start()
 
        # Savers
        app.state.engine = engine
        app.state.redis = redis_client
        app.state.kafka_producer = kafka_producer
        app.state.ws_hub = ws_hub

        # Outbox relay
        outbox_relay = OutboxRelayWorker(settings, session_factory)
        outbox_task = asyncio.create_task(_run_outbox(outbox_relay))

        # Kafka consumer for saga events
        saga_consumer = EventConsumer(settings)
        consumer_task = asyncio.create_task(
            _run_saga_consumer(
                settings,
                saga_consumer,
                kafka_handlers.build_handlers(settings, session_factory, ws_hub),
            )
        )

        try:
            yield {}
        finally:
            outbox_task.cancel()
            consumer_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await asyncio.gather(outbox_task, consumer_task, return_exceptions=True)
            await outbox_relay.stop()
            await saga_consumer.stop()
            await kafka_producer.stop()
            await redis_client.aclose()
            await engine.dispose()

    app.router.lifespan_context = lifespan

    # ----- middleware (order matters: outer first) -----
    app.add_middleware(CorrelationIdMiddleware)
    app.add_middleware(MetricsMiddleware, metrics=metrics)

    # ----- error handling -----
    register_error_handlers(app)

    # ----- routers -----
    app.include_router(health_router)
    app.include_router(orders_router)
    app.include_router(ws_router)

    # ----- GraphQL (mounted at /graphql) -----
    async def graphql_context(request: Request) -> dict[str, object]:
        return {
            "order_resolver": request.app.state.order_resolver,
        }

    app.include_router(
        GraphQLRouter(graphql_schema, context_getter=graphql_context),
        prefix="/graphql",
        include_in_schema=False,
    )

    # ----- Prometheus scrape endpoint -----
    @app.get("/metrics", include_in_schema=False)
    async def prometheus_metrics() -> str:
        return generate_latest().decode()

    @app.get("/", include_in_schema=False)
    async def root() -> dict[str, str]:
        return {"service": settings.service_name, "status": "ok"}

    return app


async def _run_outbox(relay: OutboxRelayWorker) -> None:
    while True:
        try:
            await relay.start()
            return
        except Exception as exc:  # noqa: BLE001
            logger.warning("outbox_relay_crashed", error=str(exc))
            await relay.stop()
            await asyncio.sleep(5)


async def _run_saga_consumer(
    settings: Settings,
    consumer: EventConsumer,
    handlers: dict,
) -> None:
    while True:
        try:
            for topic, handler in handlers.items():
                consumer.register_handler(topic, handler)
            async for topic, payload in consumer.consume():
                handler = handlers[topic]
                await handler(payload)
            return
        except Exception as exc:  # noqa: BLE001
            logger.warning("saga_consumer_crashed", error=str(exc))
            await asyncio.sleep(5)


app = create_app()







