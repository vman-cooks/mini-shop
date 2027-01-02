"""REST API — order endpoints."""
 
from __future__ import annotations
 
import uuid
 
from fastapi import APIRouter, Depends, Query, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession
 
from services.order_service.app.repositories.order_repo import OrderRepository
from services.order_service.app.services.order_command_service import (
    OrderCommandService,
)
from services.order_service.app.services.order_query_service import OrderQueryService
from shared.core.config import Settings, get_settings
from shared.schemas.errors import ApiError
from shared.schemas.responses import Envelope
from shared.db.postgres import get_session_factory
 
router = APIRouter(prefix="/api/v1/orders", tags=["orders"])
 
 
# ----- dependencies ------------------------------------------------------------
 
async def get_db_session() -> AsyncSession:
    """Yield a session with transaction handling."""
 
    factory = get_session_factory()
    async with factory() as session:
        yield session
 
 
def get_command_service(
    session: AsyncSession = Depends(get_db_session),
) -> OrderCommandService:
    return OrderCommandService(OrderRepository(session))
 
 
def get_query_service(
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> OrderQueryService:
    return OrderQueryService(OrderRepository(session), settings)
 
 
# ----- routes ------------------------------------------------------------------

@router.post(
    "",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=Envelope[dict],
)
async def create_order(
    payload: dict,
    service: OrderCommandService = Depends(get_command_service),
) -> Envelope[dict]:
    """Accept an order-command (saga: validate -> charge -> fulfil)."""

    result = await service.create_order(
        customer_id=payload["customer_id"],
        idempotency_key=payload["idempotency_key"],
        items=payload["items"],
        currency=payload.get("currency", "EUR"),
    )
    return Envelope(data={"order_id": str(result.id), "status": result.status.value})


@router.get(
    "",
    response_model=Envelope[dict],
)
async def list_orders(
    customer_id: str = Query(...),
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    cursor: str | None = Query(default=None),
    service: OrderQueryService = Depends(get_query_service),
) -> Envelope[dict]:
    """List orders for the authenticated customer."""

    page = await service.list_orders(
        customer_id,
        limit=limit,
        cursor=cursor,
        status=status_filter,
    )
    return Envelope(data=page)


@router.get(
    "/{order_id}",
    response_model=Envelope[dict],
    responses={404: {"model": Envelope[None]}},
)
async def get_order(
    order_id: uuid.UUID,
    service: OrderQueryService = Depends(get_query_service),
) -> Envelope[dict] | JSONResponse:
    """Fetch one order's projection."""

    view = await service.get_order_view(order_id)
    if view is None:
        return JSONResponse(
            status_code=404,
            content=Envelope(
                error=ApiError(code="ORDER_NOT_FOUND", message="order not found")
            ).model_dump(exclude_none=True),
        )
    return Envelope(data=view)


@router.delete(
    "/{order_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def cancel_order(
    order_id: uuid.UUID,
    reason: str = "customer_requested",
    service: OrderCommandService = Depends(get_command_service),
) -> Response:
    """Cancel an order that has not yet been paid."""

    await service.cancel_order(order_id, reason=reason)
    return Response(status_code=status.HTTP_204_NO_CONTENT)






