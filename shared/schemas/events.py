"""Domain event Pydantic schemas — the Python-side contract definitions.
 
These mirror `contracts/avro/*.avsc` and are used by producers/consumers for
validation before Avro serialization and re-validation after deserialization.
"""
 
from __future__ import annotations
 
from datetime import datetime
from enum import StrEnum
from uuid import UUID
 
from pydantic import BaseModel, Field
 
 
class Currency(StrEnum):
    """ISO-4217 currencies supported by the platform."""
 
    EUR = "EUR"
    USD = "USD"
    GBP = "GBP"
 
 
class Severity(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"
 
 
class OrderItemEvent(BaseModel):
    sku: str
    name: str
    quantity: int = Field(ge=1)
    unit_price_cents: int = Field(ge=0)
 
 
class DomainEvent(BaseModel):
    """Base fields every domain event shares."""
 
    event_id: str
    correlation_id: str
    occurred_at: datetime
 
 
class OrderCreatedEvent(DomainEvent):
    order_id: str
    customer_id: str
    total_amount_cents: int = Field(ge=0)
    currency: Currency
    items: list[OrderItemEvent]
 
 
class OrderValidatedEvent(DomainEvent):
    order_id: str
    customer_id: str
    total_amount_cents: int = Field(ge=0)
    currency: Currency
    item_count: int = Field(ge=1)
 

class PaymentProcessedEvent(DomainEvent):
    payment_id: str
    order_id: str
    customer_id: str
    amount_cents: int = Field(ge=0)
    currency: Currency
    provider_reference: str
    processed_at: datetime


class PaymentFailedEvent(DomainEvent):
    payment_id: str
    order_id: str
    customer_id: str
    amount_cents: int = Field(ge=0)
    currency: Currency
    failure_reason: str


class InventoryReservedEvent(DomainEvent):
    reservation_id: str
    order_id: str
    sku: str
    quantity: int = Field(ge=1)
    expires_at: datetime


class FraudAlertEvent(DomainEvent):
    alert_id: str
    payment_id: str
    order_id: str
    customer_id: str
    severity: Severity
    risk_score: int = Field(ge=0, le=100)
    rule_hits: list[str] = Field(default_factory=list)


class AuditEvent(DomainEvent):
    audit_id: str
    service_name: str
    actor_id: str | None = None
    action: str
    resource_type: str | None = None
    resource_id: str | None = None
    outcome: str = "ALLOW"
    metadata: dict[str, str] = Field(default_factory=dict)


def event_id_or_new(existing: str | None = None) -> str:
    """Return `existing` or a fresh UUID4 string — helper for event builders."""

    return existing or str(UUID(int=int.from_bytes(__import__("os").urandom(16), "big")))







