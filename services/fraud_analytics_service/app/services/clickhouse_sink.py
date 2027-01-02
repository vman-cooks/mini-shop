"""Scheduled/batched ingestion of payment events into ClickHouse."""
 
from __future__ import annotations
 
import asyncio
import structlog
 
from shared.core.config import Settings
from shared.db.clickhouse import ClickHouseClient
 
logger = structlog.get_logger(__name__)
 
 
class ClickHouseSink:
    """Accumulates events in memory and flushes on schedule or size."""
 
    # Must match infra/clickhouse/init.sql table structure.
    COLUMNS = [
        "event_id",
        "payment_id",
        "order_id",
        "customer_id",
        "amount_cents",
        "currency",
        "risk_score",
        "rule_hits",
        "processed_at",
    ]
 
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client: ClickHouseClient | None = None
        self._buffer: list[dict] = []
        self._buffer_limit = 100
        self._flush_interval = 5.0
 
    async def connect(self) -> None:
        self._client = ClickHouseClient(self._settings)
        await self._client.connect()
 
    async def add(self, row: dict) -> None:
        self._buffer.append(row)
        if len(self._buffer) >= self._buffer_limit:
            await self.flush()
 
    async def flush(self) -> int:
        if not self._buffer:
            return 0
        client = await self._ensure_client()
        rows = [list(row.values()) for row in self._buffer]
        await client.insert(
            "payment_events",
            self.COLUMNS,
            rows,
        )
        logger.info("clickhouse_flush", rows=len(rows))
        self._buffer.clear()
        return len(rows)
 
    async def recent_alerts(self, limit: int) -> list[dict]:
        client = await self._ensure_client()
        rows = await client.query(
            """
            SELECT * FROM payment_events
            WHERE risk_score >= 50
            ORDER BY processed_at DESC
            LIMIT %(limit)s
            """,
            parameters={"limit": limit},
        )
        return rows
 
    async def run_flush_loop(self) -> None:
        """Background task: flush buffer periodically."""
 
        while True:
            try:
                await self.flush()
            except Exception as exc:  # noqa: BLE001
                logger.warning("clickhouse_flush_error", error=str(exc))
            await asyncio.sleep(self._flush_interval)
 
    async def close(self) -> None:
        if self._client is not None:
            await self._client.close()
 
    async def _ensure_client(self) -> ClickHouseClient:
        if self._client is None:
            await self.connect()
        return self._client  # type: ignore[return-value]
 






