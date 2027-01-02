"""Kafka topic auto-creation and partition management utilities."""
 
from __future__ import annotations
 
import structlog
from confluent_kafka.admin import AdminClient, NewTopic
 
from shared.core.config import Settings
 
logger = structlog.get_logger(__name__)
 
 
# Topics with their default partitions / replication factor for local dev.
DEFAULT_TOPICS: list[tuple[str, int, int]] = [
    ("orders.events", 12, 1),
    ("payments.events", 12, 1),
    ("inventory.events", 6, 1),
    ("fraud.alerts", 3, 1),
    ("audit.events", 6, 1),
    ("orders.events.dlq", 6, 1),
    ("payments.events.dlq", 6, 1),
    ("inventory.events.dlq", 3, 1),
    ("fraud.alerts.dlq", 3, 1),
    ("audit.events.dlq", 3, 1),
]
 
 
def ensure_topics_exist(settings: Settings) -> None:
    """Create any missing topics (idempotent) and log the outcome."""
 
    config = {"bootstrap.servers": settings.kafka_bootstrap_servers}
    client = AdminClient(config=config)
 
    existing = client.list_topics(timeout=10).topics.keys()
    to_create = [
        NewTopic(
            topic=topic,
            num_partitions=partitions,
            replication_factor=replication,
        )
        for topic, partitions, replication in DEFAULT_TOPICS
        if topic not in existing
    ]
    if not to_create:
        logger.info("kafka_topics_up_to_date")
        return
 
    futures = client.create_topics(to_create, operation_timeout=10)
    for topic, future in futures.items():
        try:
            future.result()
            logger.info("kafka_topic_provisioned", topic=topic)
        except Exception as exc:  # noqa: BLE001
            # "Topic already exists" is not actionable — log and continue.
            error_str = str(exc)
            if "already exists" not in error_str.lower():
                logger.error("kafka_topic_create_failed", topic=topic, error=error_str)
            else:
                logger.debug("kafka_topic_exists", topic=topic)
 
    logger.info("kafka_topics_provisioned", count=len(to_create))
 
 
 
 
 
 
 
 
 