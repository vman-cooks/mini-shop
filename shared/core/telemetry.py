"""OpenTelemetry + Prometheus observability bootstrap.
 
`init_telemetry` wires:
  * OTLP gRPC trace exporter (Jaeger / OTel Collector)
  * OTLP gRPC metric exporter
  * Prometheus pull endpoint data (prometheus_client registry)
 
`PromMetrics` exposes the platform-wide RED metrics used by the Grafana
dashboards under infra/grafana/dashboards/.
"""
 
from __future__ import annotations
 
from functools import partial
 
from opentelemetry import metrics, trace
from opentelemetry.exporter.otlp.proto.grpc.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from prometheus_client import Counter, Histogram
 
from shared.core.config import Settings
 
SERVICE_LABELS = ("service",)
 
 
class PromMetrics:
    """Platform-wide Prometheus metrics — import once, share via app.state."""
 
    def __init__(self) -> None:
        self.http_requests_total = Counter(
            "fintech_http_requests_total",
            "Total HTTP requests handled",
            [*SERVICE_LABELS, "method", "path", "status"],
        )
        self.http_request_duration_seconds = Histogram(
            "fintech_http_request_duration_seconds",
            "HTTP request latency",
            [*SERVICE_LABELS, "method", "path"],
            buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10),
        )
        self.kafka_messages_total = Counter(
            "fintech_kafka_messages_total",
            "Kafka messages produced/consumed",
            [*SERVICE_LABELS, "direction", "topic"],
        )
        self.kafka_dlq_total = Counter(
            "fintech_kafka_dlq_total",
            "Messages routed to a dead-letter queue",
            [*SERVICE_LABELS, "topic"],
        )
        self.events_processed_total = Counter(
            "fintech_events_processed_total",
            "Domain events processed",
            [*SERVICE_LABELS, "event_type", "outcome"],
        )
 
    def bind_service(self, service_name: str) -> None:
        """Prebind the `service` label so call sites stay terse.
 
        After binding, call sites look like:
            metrics.http_requests_total(method="GET", path="/x", status="200").inc()
        """
 
        self.http_requests_total = partial(self.http_requests_total.labels, service_name)
        self.http_request_duration_seconds = partial(
            self.http_request_duration_seconds.labels, service_name
        )
        self.kafka_messages_total = partial(self.kafka_messages_total.labels, service_name)
        self.kafka_dlq_total = partial(self.kafka_dlq_total.labels, service_name)
        self.events_processed_total = partial(self.events_processed_total.labels, service_name)
 
 
def init_telemetry(settings: Settings) -> None:
    """Configure process-wide OTel providers (idempotent)."""
 
    if settings.otel_sdk_disabled:
        return
    if isinstance(trace.get_tracer_provider(), TracerProvider):
        return  # already initialised (e.g. in tests)

    resource = Resource.create(
        {
            "service.name": settings.service_name,
            "deployment.environment": settings.environment,
        }
    )

    tracer_provider = TracerProvider(resource=resource)
    tracer_provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter(endpoint=settings.otel_exporter_otlp_endpoint))
    )
    trace.set_tracer_provider(tracer_provider)

    meter_provider = MeterProvider(
        resource=resource,
        metric_readers=[
            PeriodicExportingMetricReader(
                OTLPMetricExporter(endpoint=settings.otel_exporter_otlp_endpoint),
                export_interval_millis=15_000,
            )
        ],
    )
    metrics.set_meter_provider(meter_provider)


def get_tracer(name: str) -> trace.Tracer:
    return trace.get_tracer(name, schema_url="https://fintech.example.com/otel")


def get_meter(name: str) -> metrics.Meter:
    return metrics.get_meter(name)







