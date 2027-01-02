"""Correlation-ID middleware.
 
Reads `X-Request-ID` (falls back to uuid4) and binds it into structlog's
contextvars so every subsequent log line carries it. Also sets the value on
response headers for downstream consumers.
"""
 
from __future__ import annotations
 
import uuid
 
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from structlog.contextvars import bind_contextvars
 
 
class CorrelationIdMiddleware(BaseHTTPMiddleware):
    """Inject `X-Request-ID` (or generate) for each request."""
 
    HEADER_NAME = "X-Request-ID"
 
    async def dispatch(self, request: Request, call_next):
        correlation_id = request.headers.get(self.HEADER_NAME) or str(uuid.uuid4())
        bind_contextvars(correlation_id=correlation_id)
        request.state.correlation_id = correlation_id
        response = await call_next(request)
        response.headers[self.HEADER_NAME] = correlation_id
        return response
 
 
 
 
 

