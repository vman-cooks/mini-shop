-- ClickHouse schema bootstrap
-- Tables for the real-time analytics pipeline.
 
CREATE DATABASE IF NOT EXISTS analytics;
USE analytics;
 
-- Append-only raw payment-events table. Column order must match
-- services/fraud_analytics_service/app/services/clickhouse_sink.py.
CREATE TABLE IF NOT EXISTS payment_events (
    event_id       String,
    payment_id     String,
    order_id       String,
    customer_id    String,
    amount_cents   UInt64,
    currency       FixedString(3),
    risk_score     UInt8,
    rule_hits      String,
    processed_at   DateTime64(3, 'UTC')
)
ENGINE = MergeTree()
ORDER BY (processed_at, customer_id)
TTL processed_at + INTERVAL 30 DAY
SETTINGS index_granularity = 8192;
 
-- Hourly rollup per customer (used by dashboards).
CREATE TABLE IF NOT EXISTS payment_events_hourly (
    hour            DateTime,
    customer_id     String,
    currency        FixedString(3),
    total_amount    UInt64,
    approved_count  UInt32,
    fraud_alert_count UInt32
)
ENGINE = SummingMergeTree()
ORDER BY (hour, customer_id, currency);
 
-- Materialised view — feeds hourly rollups from the raw table.
CREATE MATERIALIZED VIEW IF NOT EXISTS mv_payment_events_hourly
TO payment_events_hourly AS
SELECT
    toStartOfHour(processed_at) AS hour,
    customer_id,
    currency,
    sum(amount_cents) AS total_amount,
    countIf(risk_score < 70) AS approved_count,
    countIf(risk_score >= 70) AS fraud_alert_count
FROM payment_events
GROUP BY hour, customer_id, currency;
 
 
 
 
 
 
 
 
 
 