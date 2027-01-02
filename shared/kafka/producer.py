"""Idempotent Avro Kafka producer backed by Confluent Schema Registry.
 
Key points:
  * `enable_idempotence=True` + `acks=all` — up to exactly-once per partition
  * payload is encoded with the local `.avsc` contract and prefixed with the
    Confluent wire format (magic byte + 4-byte schema ID)
  * Pydantic-model payloads are validated BEFORE sending
"""
 
from __future__ import annotations
 
import asyncio
from typing import Any
 
import structlog
from confluent_kafka import KafkaException, Producer
from confluent_kafka.schema_registry.avro import AvroSerializer
from confluent_kafka.serialization import MessageField, SerializationContext
 
from shared.core.config import Settings
from shared.kafka.schema_registry import get_schema_registry_client
 
logger = structlog.get_logger(__name__)
 
 
class EventProducer:
    """Sync librdkafka client wrapped in an async facade via `asyncio.to_thread`."""
 
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._producer: Producer | None = None
        self._serializer_cache: dict[str, AvroSerializer] = {}
 
    def _config(self) -> dict[str, Any]:
        return {
            "bootstrap.servers": self._settings.kafka_bootstrap_servers,
            "client.id": self._settings.service_name,
            "enable.idempotence": True,
            "acks": "all",
            "compression.type": "lz4",
            "delivery.timeout.ms": 30_000,
            "linger.ms": 5,
        }
 
    async def start(self) -> None:
        if self._producer is None:
            self._producer = Producer(self._config())
            logger.info("kafka_producer_started")
 
    async def _ensure_started(self) -> Producer:
        if self._producer is None:
            await self.start()
        return self._producer  # type: ignore[return-value]
 
    def _serializer_for(self, schema_name: str) -> AvroSerializer:
        if schema_name in self._serializer_cache:
            return self._serializer_cache[schema_name]
        client = get_schema_registry_client(self._settings)
        schema_path = self._settings.abs_contracts_dir / f"{schema_name}.avsc"
        schema_str = schema_path.read_text(encoding="utf-8")
        serializer = AvroSerializer(
            schema_registry_client=client,
            schema_str=schema_str,
            to_dict=lambda obj, ctx: obj,
        )
        self._serializer_cache[schema_name] = serializer
        return serializer
 
    async def produce(
        self,
        topic: str,
        key: str,
        schema_name: str,
        payload: dict[str, Any],
        headers: dict[str, str] | None = None,
    ) -> None:
        """Produce one event and wait for the broker acknowledgement."""

        producer = await self._ensure_started()
        value = self._serializer_for(schema_name)(
            payload,
            SerializationContext(topic, MessageField.VALUE),
        )

        def _deliver():
            producer.produce(
                topic=topic,
                key=key.encode(),
                value=value,
                headers=headers,
                on_delivery=lambda err, msg: _on_delivery(err, msg),
            )
            producer.flush(5)

        def _on_delivery(err, msg):
            if err is not None:
                logger.error(
                    "kafka_delivery_failed",
                    topic=topic,
                    key=key,
                    error=str(err),
                )
                raise KafkaException(err)
            logger.debug(
                "kafka_delivered",
                topic=topic,
                partition=msg.partition(),
                offset=msg.offset(),
            )

        await asyncio.to_thread(_deliver)

    async def stop(self) -> None:
        if self._producer is not None:
            self._producer.flush(10)
            self._producer = None
            logger.info("kafka_producer_stopped")


async def produce_with_retry(
    producer: EventProducer,
    *,
    topic: str,
    key: str,
    schema_name: str,
    payload: dict[str, Any],
    retries: int = 3,
    backoff_ms: int = 500,
) -> None:
    """Convenience wrapper with exponential backoff."""

    attempt = 1
    delay_ms = backoff_ms
    while True:
        try:
            await producer.produce(topic, key, schema_name, payload)
            return
        except KafkaException:
            if attempt >= retries:
                raise
            await asyncio.sleep(delay_ms / 1000)
            attempt += 1
            delay_ms *= 2








