"""Declarative base + common column mixins for all Postgres-backed models."""
 
from __future__ import annotations
 
import uuid
from datetime import UTC, datetime
 
from sqlalchemy import UUID as SQLUUID
from sqlalchemy import func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
 
 
class Base(DeclarativeBase):
    """Project-wide declarative base."""
 
    pass
 
 
class UUIDPkMixin:
    """UUID primary key (Postgres native uuid, generated client-side)."""
 
    id: Mapped[uuid.UUID] = mapped_column(
        SQLUUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
 
 
class TimestampMixin:
    """created_at / updated_at maintained by the database."""
 
    created_at: Mapped[datetime] = mapped_column(
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
 
 
def utcnow() -> datetime:
    """Timezone-aware UTC now (UTC column defaults)."""
 
    return datetime.now(UTC)
 





