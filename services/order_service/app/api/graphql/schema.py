"""Strawberry GraphQL schema for the order service.
 
Exposes the read side as a typesafe graph — handy for frontends that need a
specific subset of fields.
"""
 
from __future__ import annotations
 
import uuid
from datetime import datetime
from typing import Any
 
import strawberry
 
from services.order_service.app.api.graphql.resolvers import OrderResolver
 
 
@strawberry.type
class OrderItemType:
    sku: str
    name: str
    quantity: int
    unit_price_cents: int
    total_cents: int
 
 
@strawberry.type
class OrderType:
    id: str
    customer_id: str
    status: str
    total_amount_cents: int
    currency: str
    correlation_id: str
    items: list[OrderItemType]
    created_at: datetime | None
 
 
@strawberry.type
class OrdersPageType:
    items: list[OrderType]
    next_cursor: str | None
 
 
@strawberry.type
class Query:
    @strawberry.field
    async def order(self, info, id: strawberry.ID) -> OrderType | None:
        resolver: OrderResolver = info.context["order_resolver"]
        view = await resolver.get_order(uuid.UUID(str(id)))
        if view is None:
            return None
        return _map_view(view)
 
    @strawberry.field
    async def orders(
        self,
        info,
        customer_id: str,
        limit: int = 50,
        cursor: str | None = None,
    ) -> OrdersPageType:
        resolver: OrderResolver = info.context["order_resolver"]
        page = await resolver.list_orders(customer_id, limit=limit, cursor=cursor)
        return OrdersPageType(
            items=[_map_view(view) for view in page["items"]],
            next_cursor=page["next_cursor"],
        )
 
 
def _map_view(view: dict[str, Any]) -> OrderType:
    return OrderType(
        id=view["id"],
        customer_id=view["customer_id"],
        status=view["status"],
        total_amount_cents=view["total_amount_cents"],
        currency=view["currency"],
        correlation_id=view["correlation_id"],
        items=[
            OrderItemType(
                sku=item["sku"],
                name=item["name"],
                quantity=item["quantity"],
                unit_price_cents=item["unit_price_cents"],
                total_cents=item["total_cents"],
            )
            for item in view["items"]
        ],
        created_at=(
            datetime.fromisoformat(view["created_at"]) if view.get("created_at") else None
        ),
    )
 

schema = strawberry.Schema(query=Query)


__all__ = ["schema"]






