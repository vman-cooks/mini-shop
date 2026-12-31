# The Order Service Dockerfile is a multi-stage build:
#   1. builder          — installs dependencies with uv (lockfile-faithful)
#   2. runtime          — distroless-ish battleground: only caches + venv
# Final image runs a non-root user with an aiohttp/uvicorn entrypoint.

FROM ghcr.io/astral-sh/uv:0.5-alpine AS builder

WORKDIR /app

# Copy dependency manifests before the source so Docker caching is effective.
COPY pyproject.toml uv.lock ./

# Sync locked dependencies into a standalone venv (runtime only).
RUN uv sync --frozen --no-dev --no-install-workspace --compile-bytecode

# Copy application source.
COPY shared/ shared/
COPY services/order_service/ services/order_service/
COPY contracts/ contracts/

# ------------- runtime stage -------------
FROM python:3.12-alpine AS runtime

# Create non-root user
RUN adduser -D -u 10001 appuser

WORKDIR /app

# Bring the venv built in stage 1.
COPY --from=builder /app/.venv /app/.venv
COPY --from=builder /app/shared /app/shared
COPY --from=builder /app/services /app/services
COPY --from=builder /app/contracts /app/contracts

# Runtime env defaults (override with CRI runtime env vars)
ENV PATH="/app/.venv/bin:$PATH" \
    SERVICE_NAME=order-service \
    PYTHONPATH=/app \
    PYTHONUNBUFFERED=1 \
    LOG_LEVEL=INFO

USER appuser

EXPOSE 8080

CMD ["uvicorn", "services.order_service.app.main:app", "--host", "0.0.0.0", "--port", "8080", "--workers", "2"]






