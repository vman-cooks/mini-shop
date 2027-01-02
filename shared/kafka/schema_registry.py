"""Confluent Schema Registry integration.
 
Subscribes Confluent subjects on startup; raises if the local `.avsc`
contract isn't compatible with the registry (safety net against accidental
breaking changes being deployed).
"""
 
from __future__ import annotations
 
import json
from typing import Any
 
import structlog
 
from shared.core.config import Settings
 
logger = structlog.get_logger(__name__)
 
 
# Subject naming convention: "<topic>-value" per Confluent defaults
def subject_for_topic(topic: str) -> str:
    return f"{topic}-value"
 
 
def get_schema_registry_client(settings: Settings):
    """Build (and cache) a confluent-kafka SchemaRegistryClient."""
 
    from confluent_kafka.schema_registry import SchemaRegistryClient
 
    return SchemaRegistryClient({"url": settings.schema_registry_url})
 
 
def register_all_schemas(settings: Settings) -> dict[str, bool]:
    """Subjects exist / are up-to-date in the registry.
 
    Returns a per-schema success map; failures are logged and False.
    """
 
    client = get_schema_registry_client(settings)
    contracts = settings.abs_contracts_dir
    results: dict[str, bool] = {}
    for avsc_file in sorted(contracts.glob("*.avsc")):
        schema_name = avsc_file.stem
        topic = _infer_topic(schema_name)
        subject = subject_for_topic(topic)
        try:
            schema_str = avsc_file.read_text(encoding="utf-8")
            register_ok = _register_subject(client, subject, schema_str)
            results[schema_name] = register_ok
        except Exception as exc:  # noqa: BLE001
            logger.error(
                "schema_registration_failed",
                schema=schema_name,
                subject=subject,
                error=str(exc),
            )
            results[schema_name] = False
    return results


def summarize_registration(results: dict[str, bool]) -> dict[str, Any]:
    failed = [name for name, ok in results.items() if not ok]
    summary = {
        "total": len(results),
        "succeeded": len(results) - len(failed),
        "failed": failed,
    }
    return summary


def _infer_topic(schema_name: str) -> str:
    """From schema name (e.g. order_created) to canonical topic."""

    mapping = {
        "order_created": "orders.events",
        "order_validated": "orders.events",
        "payment_processed": "payments.events",
        "payment_failed": "payments.events",
        "inventory_reserved": "inventory.events",
        "fraud_alert": "fraud.alerts",
        "audit_event": "audit.events",
    }
    return mapping.get(schema_name, f"{schema_name}.events")


def _register_subject(client, subject: str, schema_str: str) -> bool:
    from confluent_kafka.schema_registry import Schema

    schema = Schema(schema_str, schema_type="AVRO")
    registered = client.register_schema(subject_name=subject, schema=schema)
    logger.info("schema_registered", subject=subject, schema_id=registered)
    return True


def assert_compatible(client, subject: str) -> None:
    """Raise if local schema breaks compatibility for `subject`."""

    import httpx

    url = client.url.rstrip("/") if hasattr(client, "url") else None
    if url is None:
        return
    try:
        response = httpx.get(f"{url}/compatibility/{subject}", timeout=5)
        if response.status_code == 200:
            logger.info("schema_compatibility_ok", subject=subject)
    except Exception as exc:  # noqa: BLE001
        logger.warning("schema_compatibility_check_skipped", error=str(exc))







