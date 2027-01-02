"""Generic API response envelope and reference schemas.
 
All HTTP responses from the platform's services use `Envelope[T]`:
 
    {
      "data": <payload|null>,
      "error": {"code": ..., "message": ..., "request_id": ...} | null,
      "meta": {"request_id": ..., ...}
    }
 
The `error` and `meta` parts live in `shared/schemas/errors.py`.
"""
 
from __future__ import annotations
 
from typing import Generic, TypeVar
 
from pydantic import BaseModel
 
from shared.schemas.errors import ApiError, ResponseMeta
 
T = TypeVar("T")
 
 
class Envelope(BaseModel, Generic[T]):
    """Uniform HTTP response envelope."""
 
    data: T | None = None
    error: ApiError | None = None
    meta: ResponseMeta
 
 
class HealthResponse(BaseModel):
    """Liveness probe response."""
 
    status: str = "up"


class ReadyComponent(BaseModel):
    """One dependency's readiness check result."""

    ok: bool
    detail: str


class ReadyResponse(BaseModel):
    """Readiness probe response — ready=True only when every dependency is up."""

    ready: bool
    components: dict[str, ReadyComponent]


def ok_response(data: T, meta: ResponseMeta | None = None) -> Envelope[T]:
    """Build a successful envelope."""

    return Envelope(data=data, meta=meta or ResponseMeta())


def error_response(error: ApiError, meta: ResponseMeta | None = None) -> Envelope[None]:
    """Build an error envelope."""

    return Envelope(data=None, error=error, meta=meta or ResponseMeta())





