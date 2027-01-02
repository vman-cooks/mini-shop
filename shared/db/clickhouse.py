"""Async ClickHouse client for OLAP analytics.
 
Uses clickhouse-connect (async API over HTTP). Buffers events and flushes in
batches to avoid small-block insert pressure on MergeTree tables.
"""
 
from __future__ import annotations
 
import asyncio
from datetime import datetime
from typing import Any, Iterable
 
import structlog
 
from shared.core.config import Settings
 
logger = structlog.get_logger(__name__)
 
 
class ClickHouseClient:
    """Buffered, batched writer for domain events."""
 
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client = None
        self._buffer: list[dict[str, Any]] = []
        self._lock = asyncio.Lock()
        self._flush_interval = 1.0  # seconds
 
    async def connect(self) -> None:
        """Establish client lazily on first use."""
 
        if self._client is not None:
            return
        import clickhouse_connect
 
        self._client = clickhouse_connect.get_client(
            host=self._settings.clickhouse_host,
            port=self._settings.clickhouse_port,
            username=self._settings.clickhouse_user,
            password=self._settings.clickhouse_password,
            database=self._settings.clickhouse_database,
        )
        logger.info("clickhouse_connected", host=self._settings.clickhouse_host)
 
    async def insert(
        self,
        table: str,
        columns: Iterable[str],
        events: Iterable[Iterable[Any]],
    ) -> None:
        """Insert rows into `table` (list of column names + row iterables)."""
 
        client = await self._ensure_client()
        rows = [list(event) for event in events]
        if not rows:
            return
        client.insert(table, rows, column_names=list(columns))
        logger.debug("clickhouse_insert", table=table, rows=len(rows))
 
    async def _ensure_client(self):
        if self._client is None:
            await self.connect()
        return self._client
 
    async def flush_metrics(
        self,
        table: str,
        rows: list[dict[str, Any]],
    ) -> None:
        """Convenience: insert dict rows (auto column projection)."""
 
        if not rows:
            return
        client = await self._ensure_client()
        # Derive column order from first row; clickhouse-connect aligns dicts by key.
        columns = list(rows[0].keys())
        await client.insert(table, [[row[c] for c in columns] for row in rows], column_names=columns)
 
    async def query(
        self,
        sql: str,
        parameters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Run a query and return rows as dicts."""
 
        client = await self._ensure_client()
        result = client.query(sql, parameters=parameters)
        # clickhouse-connect returns tuple rows + column_names; map to dicts.
        names = result.column_names
        return [dict(zip(names, row, strict=True)) for row in result.result_rows]

    async def ensure_tables(self, schemas: list[str]) -> None:
        """Possibility to bootstrap tables on startup (idempotent DDL)."""

        client = await self._ensure_client()
        for ddl in schemas:
            for statement in ddl.split(";"):
                statement = statement.strip()
                if statement:
                    client.command(statement)

    async def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None







