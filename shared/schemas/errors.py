"""Error and metadata schemas used by the API response envelope."""
 
from __future__ import annotations
 
from pydantic import BaseModel, Field
 
 
class ApiError(BaseModel):
    """Machine-readable error returned in `Envelope.error`."""
 
    code: str = Field(examples=["ORDER_NOT_FOUND"])
    message: str
    request_id: str | None = None
    details: dict[str, str] = Field(default_factory=dict)
 
 
class ErrorBody(BaseModel):
    """Stand-alone error document used by exception handlers when no
    envelope context is available (e.g. 500 fallbacks)."""
 
    code: str
    message: str
 
 
class ResponseMeta(BaseModel):
    """Metadata attached to every API response."""
 
    request_id: str | None = None
 
 
# Stable, client-facing error codes. Keep them few and predictable.
ERR_VALIDATION = "VALIDATION_ERROR"
ERR_UNAUTHORIZED = "UNAUTHORIZED"
ERR_FORBIDDEN = "FORBIDDEN"
ERR_NOT_FOUND = "NOT_FOUND"
ERR_CONFLICT = "CONFLICT"
ERR_IDEMPOTENCY_CONFLICT = "IDEMPOTENCY_CONFLICT"
ERR_RATE_LIMITED = "RATE_LIMITED"
ERR_INTERNAL = "INTERNAL_ERROR"
ERR_DEPENDENCY_UNAVAILABLE = "DEPENDENCY_UNAVAILABLE"
 
 
 
 
 
 
 