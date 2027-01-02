"""Async Elasticsearch client with index-template management.
 
Used by the fraud and audit pipelines for:
  * order search (full-text + faceted)
  * immutable audit logs (append-only, ILM-managed)
"""
 
from __future__ import annotations
 
from typing import Any
 
import structlog
 
from shared.core.config import Settings
 
logger = structlog.get_logger(__name__)
 
 
class ElasticClient:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client = None
 
    async def connect(self) -> None:
        """Initialise async client (lazy)."""
 
        if self._client is not None:
            return
        from elasticsearch import AsyncElasticsearch
 
        self._client = AsyncElasticsearch([self._settings.elasticsearch_url])
        await self._client.options(request_timeout=30).ping()
        logger.info("elasticsearch_connected", url=self._settings.elasticsearch_url)
 
    async def _ensure_client(self):
        if self._client is None:
            await self.connect()
        return self._client
 
    async def ensure_index_template(
        self,
        name: str,
        template: dict[str, Any],
    ) -> None:
        """Upsert an index template (used for audit.orders-* etc.)."""
 
        client = await self._ensure_client()
        await client.indices.put_index_template(name=name, **template)
        logger.info("es_template_upserted", name=name)
 
    async def index_document(
        self,
        index: str,
        id: str,
        document: dict[str, Any],
    ) -> None:
        """Index one document (create or overwrite)."""
 
        client = await self._ensure_client()
        await client.index(index=index, id=id, document=document)
 
    async def bulk_index(
        self,
        index: str,
        documents: list[dict[str, Any]],
        id_field: str = "id",
    ) -> None:
        """Bulk-index a list of docs (id acted as routing key)."""
 
        from elasticsearch.helpers import async_bulk

        client = await self._ensure_client()
        actions = [
            {
                "_index": index,
                "_id": doc[id_field],
                "_source": doc,
            }
            for doc in documents
        ]
        await async_bulk(client, actions)

    async def search(
        self,
        index: str,
        query: dict[str, Any],
        *,
        size: int = 50,
        sort: list[dict[str, Any]] | None = None,
    ) -> list[dict[str, Any]]:
        """Run a search and return hits' `_source` dicts."""

        client = await self._ensure_client()
        body = {"query": query, "size": size}
        if sort:
            body["sort"] = sort
        response = await client.search(index=index, body=body)
        return [hit["_source"] for hit in response["hits"]["hits"]]

    async def close(self) -> None:
        if self._client is not None:
            await self._client.close()
            self._client = None










