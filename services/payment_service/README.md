# Payment Service
 
Captures customer payments, journals every movement as a **double-entry
ledger** transaction, emits `PaymentProcessed` / `PaymentFailed`, and
exposes both REST and gRPC surfaces.
 
## Architecture
 
* **REST** (`/api/v1/payments`) —HTTP capture endpoint (used by webhooks or
  manual reconciliation flows)
* **gRPC** (`PaymentService`) — service-to-service synchronous lookup /
  refunds
* **Kafka consumer** (`payment_consumer`) — saga participant that reacts to
  `ORDER_CREATED`
* **Celery tasks** — async settlement, reconciliation, retry helpers
 
## Database (`paymentdb`)
 
* `payments` — snapshot/read-cache of captured payments
* `ledger_accounts`, `ledger_transactions`, `ledger_entries` — the double
  entry journal
* `outbox_events` — shared outbox contract
 
## Run locally
 
```bash
# HTTP only
uv run uvicorn services.payment_service.app.main:app --port 8080 --reload
 
# gRPC standalone
uv run python -m services.payment_service.app.grpc.server
 
# Celery worker
uv run celery -A services.payment_service.app.workers.celery_tasks \
    worker -l INFO -Q payment.default,payment.settlement
```
 
 
 
 
 
 
 
 