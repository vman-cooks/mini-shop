"""Domain exceptions.
 
Each exception carries an HTTP status code and a stable client-facing error
code so the central error handler can translate them into the standard
response envelope without try/except blocks all over routers.
"""
 
from __future__ import annotations
 
 
class AppError(Exception):
    """Base for all application errors."""
 
    status_code = 500
    code = "INTERNAL_ERROR"
 
    def __init__(self, message: str | None = None) -> None:
        super().__init__(message or self.code)
        self.message = message or self.code
 
 
class NotFoundError(AppError):
    status_code = 404
    code = "NOT_FOUND"
 
 
class ConflictError(AppError):
    status_code = 409
    code = "CONFLICT"
 
 
class IdempotencyConflictError(ConflictError):
    """Same idempotency key submitted with a *different* payload."""
 
    code = "IDEMPOTENCY_CONFLICT"
 
 
class UnauthorizedError(AppError):
    status_code = 401
    code = "UNAUTHORIZED"
 
 
class ForbiddenError(AppError):
    status_code = 403
    code = "FORBIDDEN"
 
 
class ValidationError(AppError):
    status_code = 422
    code = "VALIDATION_ERROR"


class RateLimitedError(AppError):
    status_code = 429
    code = "RATE_LIMITED"


class DependencyUnavailableError(AppError):
    status_code = 503
    code = "DEPENDENCY_UNAVAILABLE"







