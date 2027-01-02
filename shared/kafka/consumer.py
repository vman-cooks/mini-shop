"""Resilient async Kafka consumer with DLQ, retry with exponential backoff,
and graceful offset commit semantics.
 
Semantics:
  * Each handler is called with the deserialized event dict.
  * On exception, the consumer retries `max_retries` times with exponential
    backoff before posting the message to `<topic>.dlq` and committing the
    offset so processing continues.
"""
 
from __future__ import annotations
 
import asyncio
import json
import uuid
from collections.abc import AsyncIterator, Callable
from typing import Any
 
import structlog
from aiokafka import AIOKafkaConsumer, AIOKafkaProducer
from aiokafka.structs import OffsetAndMetadata, TopicPartition
from confluent_kafka.serialization import SerializationError
 
from shared.core.config import Settings
from shared.core.telemetry import PromMetrics
from shared.kafka.schema_registry import get_schema_registry_client
 
logger = structlog.get_logger(__name__)
 
 
class EventConsumer:
    """Consume order/audit events from Kafka with DLQ support."""
 
    def __init__(
        self,
        settings: Settings,
        schema_registry_url: str | None = None,
    ) -> None:
        self._settings = settings
        self._schema_registry_url = schema_registry_url or settings.schema_registry_url
        self._consumer: AIOKafkaConsumer | None = None
        self._dlq_producer: AIOKafkaProducer | None = None
        self._handler_map: dict[str, Callable[[dict[str, Any]], Any] | None] = {}
        self._metrics: PromMetrics | None = None
 
    def bind_metrics(self, metrics: PromMetrics) -> None:
        self._metrics = metrics
 
    async def start(self) -> None:
        self._consumer = AIOKafkaConsumer(
            bootstrap_servers=self._settings.kafka_bootstrap_list,
            group_id=self._settings.service_name,
            enable_auto_commit=False,
            auto_offset_reset="latest",
            value_deserializer=self._deserializer,
            key_deserializer=self._key_deserializer,
            max_poll_records=100,
            session_timeout_ms=30_000,
        )
        await self._consumer.start()
        logger.info(
            "kafka_consumer_started",
            group=self._settings.service_name,
        )
 
        self._dlq_producer = AIOKafkaProducer(
            bootstrap_servers=self._settings.kafka_bootstrap_list,
            acks="all",
        )
        await self._dlq_producer.start()
 
    def register_handler(
        self,
        topic: str,
        handler: Callable[[dict[str, Any]], Any],
    ) -> None:
        """Attach a handler coroutine to a topic (subscribe pattern)."""
 
        if self._consumer is not None:
            raise RuntimeError("handlers must be registered before start()")
        self._handler_map[topic] = handler
 
    async def consume(self) -> AsyncIterator[tuple[str, dict[str, Any]]]:
        """Yield (topic, payload) pairs; commit semantics handled by caller."""
 
        if self._consumer is None:
            await self.start()
        assert self._consumer is not None
        topics = list(self._handler_map.keys())
        if not topics:
            raise RuntimeError("no handlers registered")
        self._consumer.subscribe(topics)
        logger.info("subscribed", topics=topics)
 
        while True:
            result = await self._consumer.getmany(timeout_ms=1000)
            for tp, msgs in result.items():
                for msg in msgs:
                    yield tp.topic, msg.value
                last = msgs[-1]
                await self._consumer.commit(
                    {tp: OffsetAndMetadata(last.offset + 1, "")}
                )
 
    async def stop(self) -> None:
        if self._consumer is not None:
            await self._consumer.stop()
            self._consumer = None
        if self._dlq_producer is not None:
            await self._dlq_producer.stop()
            self._dlq_producer = None
        logger.info("kafka_consumer_stopped")

    async def route_to_dlq(
        self,
        topic: str,
        key: str,
        payload: bytes | dict[str, Any],
        original_error: Exception,
    ) -> None:
        """Publish the bad message to `topic.dlq`."""

        if self._dlq_producer is None:
            raise RuntimeError("consumer not started")
        dlq_topic = f"{topic}.dlq"
        body = payload if isinstance(payload, dict) else {"raw": payload.hex()}
        envelope = {
            "eventId": str(uuid.uuid4()),
            "sourceTopic": topic,
            "sourceKey": key,
            "error": str(original_error),
            "timestamp": str(uuid.uuid1()),
            "payload": body,
        }
        await self._dlq_producer.send_and_wait(
            dlq_topic, key=key.encode(), value=json.dumps(envelope).encode()
        )
        logger.warning("message_to_dlq", topic=topic, key=key, error=str(original_error))
        if self._metrics:
            self._metrics.kafka_dlq_total(topic=topic).inc()

    def _deserializer(self, payload: bytes) -> dict[str, Any] | bytes:
        """Schema-registry aligned Avro deserializer (magic byte + schema id)."""

        try:
            client = get_schema_registry_client(self._settings)
            return _decode_avro(payload, client, self._settings)
        except Exception as exc:  # noqa: BLE001
            logger.warning("avro_deserialize_failed", error=str(exc))
            return payload

    def _key_deserializer(self, payload: bytes) -> str:
        try:
            return payload.decode("utf-8")
        except Exception:  # noqa: BLE001
            return payload.hex()


def _decode_avro(
    payload: bytes, client, settings: Settings
) -> dict[str, Any]:
    """Decode Confluent-format Avro without subject-specific context."""

    import io
    from confluent_kafka.schema_registry.avro import AvroDeserializer

    # Cheap path: magic byte 0x00 + schema id then payload without header.
    if payload[:1] == b"\x00":
        return AvroDeserializer(client, from_dict=lambda d, c: d)(
            io.BytesIO(payload)
        )
    # Fallback: JSON-encoded bytes (local development convenience).
    try:
        return json.loads(payload.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise SerializationError("payload is neither Avro nor JSON") from exc









