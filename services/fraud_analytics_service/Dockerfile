# Multi-stage build for the Fraud & Analytics Service

FROM ghcr.io/astral-sh/uv:0.5-alpine AS builder

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --compile-bytecode

COPY shared/ shared/
COPY services/fraud_analytics_service/ services/fraud_analytics_service/
COPY contracts/ contracts/

FROM python:3.12-alpine
RUN adduser -D -u 10001 appuser
WORKDIR /app
COPY --from=builder /app/.venv /app/.venv
COPY --from=builder /app/shared /app/shared
COPY --from=builder /app/services /app/services
COPY --from=builder /app/contracts /app/contracts

ENV PATH="/app/.venv/bin:$PATH" \
    SERVICE_NAME=fraud-service \
    PYTHONPATH=/app \
    PYTHONUNBUFFERED=1

USER appuser
EXPOSE 8080 50052

CMD ["uvicorn", "services.fraud_analytics_service.app.main:app", "--host", "0.0.0.0", "--port", "8080"]







