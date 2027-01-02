# Order Service
 
Synchronous front door for order CRUD plus the CQRS write-side of the order
saga. Publishes `OrderCreated` events via the transactional outbox and
consumes payment/inventory events to drive order state transitions.
 
## Responsibility
 
* Accept order commands (create, cancel) with idempotency guarantees
* Emit `OrderCreated` events (outbox pattern — no dual write)
* Consume `PaymentProcessed` / `PaymentFailed` / `InventoryReserved`
* Project read-optimized models (cached in Redis) for fast queries
* Expose REST (`/api/v1/orders`), GraphQL (`/graphql`), WebSocket
  (`/ws/orders/{id}`) and Prometheus (`/metrics`) surface area
 
## Local quickstart
 
```bash
# bring up infra
docker compose up -d kafka schema-registry postgres redis
 
# migrations
uv run alembic -c services/order_service/alembic.ini upgrade head
 
# run
SERVICE_NAME=order-service uv run \
    uvicorn services.order_service.app.main:app \
    --host 0.0.0.0 --port 8080 \
    --reload
```
 
Then:
 
```bash
curl -X POST http://localhost:8080/api/v1/orders \
  -H "Content-Type: application/json" \
  -d '{"customer_id":"alice","idempotency_key":"demo-1",
       "items":[{"sku":"SKU-1","name":"Widget","quantity":1,"unit_price_cents":1250}]}'
```
 
## Tests
 
```bash
uv run pytest tests/unit/test_order_command_service.py
```
 
 
 
 
 
 



