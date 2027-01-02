"""Resolver logic backing the Strawberry schema.
 
Isolation: the resolvers live in their own module so the schema file stays
purely declarative and resolvers can be unit-tested without GraphQL.
"""
 
from __future__ import annotations
 
import uuid
 
import structlog
 
from services.order_service.app.services.order_query_service import OrderQueryService
 
logger = structlog.get_logger(__name__)
 
 
class OrderResolver:
    """Adapter that fetches projections from the query service."""
 
    def __init__(self, query_service: OrderQueryService) -> None:
        self._query_service = query_service
 
    async def get_order(self, order_id: uuid.UUID) -> dict | None:
        return await self._query_service.get_order_view(order_id)
 
    async def list_orders(
        self,
        customer_id: str,
        *,
        limit: int = 50,
        cursor: str | None = None,
    ) -> dict:
        return await self._query_service.list_orders(
            customer_id,
            limit=limit,
            cursor=cursor,
        )
 
 
def get_resolver(info) -> OrderResolver:
    """Pull the resolver from the GraphQL context (set in main.py)."""
 
    resolver = info.context.get("order_resolver")
    if resolver is None:
        raise RuntimeError("order resolver not bound in context")
    return resolver
 
 
__all__ = ["OrderResolver", "get_resolver"]
 



