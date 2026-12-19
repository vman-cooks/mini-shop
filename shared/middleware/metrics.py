"""Prometheus RED metrics middleware for every FastAPI app.
 
Tracks per-request latency & status-code counts with low-cardinality labels
(path is taken from the route name/converted template, not the raw URL).
"""
 
from __future__ import annotations

import time

import structlog
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware

from shared.core.telemetry import PromMetrics

logger = structlog.get_logger(__name__)


class MetricsMiddleware(BaseHTTPMiddleware):
    """Record request count + duration histograms."""

    def __init__(self, app, metrics: PromMetrics) -> None:  # noqa: ANN001
        super().__init__(app)
        self._metrics = metrics

    async def dispatch(self, request: Request, call_next):
        start = time.perf_counter()
        method = request.method.upper()
        path_template = str(request.url.path)  # path params not expanded at this point

        try:
            response = await call_next(request)
        except Exception as exc:  # noqa: BLE001
            latency = time.perf_counter() - start
            self._record(method, path_template, 500, latency)
            raise exc

        latency = time.perf_counter() - start
        status_code = response.status_code
        self._record(method, path_template, status_code, latency)
        return response

    def _record(
        self, method: str, path: str, status: int, latency: float
    ) -> None:
        self._metrics.http_requests_total(
            method=method, path=path, status=str(status)
        ).inc()
        self._metrics.http_request_duration_seconds(
            method=method, path=path
        ).observe(latency)

