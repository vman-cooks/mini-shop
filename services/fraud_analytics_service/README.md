# Fraud & Analytics Service
 
Consumes payment events from Kafka, evaluates them in real time against a
rule engine (+ statistical anomaly detection), fires `FraudAlert` events when
a payment is risky, and sinks the full event stream to **ClickHouse** (OLAP)
and **Elasticsearch** (search/audit).
 
## Output destinations
 
| Sink | Purpose |
|---|---|
| Kafka `fraud.alerts` | Synchronous gating consumed by payment/back-office |
| ClickHouse `payment_events` | Batch analytics: volume, velocity, chargeback trends |
| Elasticsearch `fintech-payments` | Search + audit trail |
 
## Fraud evaluation flow
 
```mermaid
flowchart LR
  K[Kafka payments.events] --> S[Stream Processor]
  S --> R[RulesEngine - velocity & burst]
  S --> A[AnomalyScorer - Welford stats]
  R --> E{score >= 70}
  A --> E
  E -- yes --> P[fraud.alerts]
  E -- no  --> C[ClickHouse]
  E --> N[Elasticsearch]
```
 
## Local run
 
```bash
# FastAPI
uv run uvicorn services.fraud_analytics_service.app.main:app --port 8080
 
# gRPC
uv run python -m services.fraud_analytics_service.app.grpc.fraud_server
 
# Kafka stream processor only
uv run python -m services.fraud_analytics_service.app.workers.stream_processor
```
 
## Layout
 
```
app/
├── api/v1/analytics.py         # REST surface
├── engine/
│   ├── rules_engine.py         # Redis sliding-window rules
│   └── anomaly_scorer.py       # Welford z-score stats
├── grpc/fraud_server.py        # synchronous gating endpoint
├── services/
│   ├── clickhouse_sink.py      # batched OLAP writes
│   └── elastic_indexer.py      # ES audit/search sink
└── workers/stream_processor.py # Kafka → sinks bridge
```
 
 
 
 
 

