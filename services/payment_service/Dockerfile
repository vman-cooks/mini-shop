# Multi-stage Dockerfile for the Payment Service.

FROM ghcr.io/astral-sh/uv:0.5-alpine AS builder

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --compile-bytecode

COPY shared/ shared/
COPY services/payment_service/ services/payment_service/
COPY contracts/ contracts/

FROM python:3.12-alpine AS runtime
RUN adduser -D -u 10001 appuser
WORKDIR /app
COPY --from=builder /app/.venv /app/.venv
COPY --from=builder /app/shared /app/shared
COPY --from=builder /app/services /app/services
COPY --from=builder /app/contracts /app/contracts

ENV PATH="/app/.venv/bin:$PATH" \
    SERVICE_NAME=payment-service \
    PYTHONPATH=/app \
    PYTHONUNBUFFERED=1

USER appuser
EXPOSE 8080 50051

CMD ["uvicorn", "services.payment_service.app.main:app", "--host", "0.0.0.0", "--port", "8080", "--workers", "2"]







