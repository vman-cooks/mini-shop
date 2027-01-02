"""Central FastAPI error handlers — convert domain & framework errors into
the platform `Envelope` shape and always log structured context."""
 
from __future__ import annotations
 
import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException
 
from shared.core.exceptions import AppError
from shared.schemas.errors import ApiError, ERR_INTERNAL, ERR_VALIDATION
from shared.schemas.responses import Envelope, ResponseMeta
 
logger = structlog.get_logger(__name__)
 
 
def _error_envelope(
    code: str,
    message: str,
    request_id: str | None = None,
    status_code: int | None = None,
) -> Envelope[None]:
    api_error = ApiError(code=code, message=message, request_id=request_id)
    meta = ResponseMeta()  # request_id set by caller via metadata if desired
    return Envelope(error=api_error, meta=meta)
 
 
def register_error_handlers(app: FastAPI) -> None:
    """Attach consistent handlers onto the FastAPI app."""
 
    @app.exception_handler(AppError)
    async def _app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        body = _error_envelope(
            code=exc.code,
            message=exc.message,
            request_id=str(getattr(request.state, "request_id", "")) or None,
            status_code=exc.status_code,
        )
        logger.warning(
            "app_error",
            error_code=exc.code,
            message=exc.message,
            status=exc.status_code,
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=body.model_dump(exclude_none=True),
        )
 
    @app.exception_handler(RequestValidationError)
    async def _validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        body = _error_envelope(
            code=ERR_VALIDATION,
            message="request validation failed",
        )
        logger.info(
            "request_validation_failed",
            errors=exc.errors(),
        )
        return JSONResponse(
            status_code=422,
            content=body.model_dump(exclude_none=True),
        )
 
    @app.exception_handler(HTTPException)
    async def _http_exception_handler(
        request: Request, exc: HTTPException
    ) -> JSONResponse:
        body = _error_envelope(
            code="HTTP_ERROR",
            message=str(exc.detail),
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=body.model_dump(exclude_none=True),
            headers=exc.headers,
        )
 
    @app.exception_handler(Exception)
    async def _unhandled_exception_handler(
        request: Request, exc: Exception
    ) -> JSONResponse:
        logger.exception(
            "unhandled_exception",
            path=str(request.url.path),
            error=str(exc),
        )
        body = _error_envelope(code=ERR_INTERNAL, message="internal server error")
        return JSONResponse(
            status_code=500,
            content=body.model_dump(exclude_none=True),
        )
 
 
 
 
 
 
 

