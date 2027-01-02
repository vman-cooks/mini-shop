"""Real-time order status WebSocket channel.
 
Clients subscribe with an order id; the worker (kafka_handlers) publishes
status changes to an in-process hub that fans out to connected sockets.
For multi-instance deployments, swap the hub for a Redis pub/sub channel —
the interface stays the same.
"""
 
from __future__ import annotations
 
import asyncio
import json
import uuid
from collections import defaultdict
 
import structlog
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
 
logger = structlog.get_logger(__name__)
 
router = APIRouter(tags=["websockets"])
 
 
class OrderStatusHub:
    """Process-local pub/sub for order updates."""
 
    def __init__(self) -> None:
        self._subscribers: dict[str, set[asyncio.Queue]] = defaultdict(set)
        self._lock = asyncio.Lock()
 
    async def subscribe(self, order_id: str) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue(maxsize=100)
        async with self._lock:
            self._subscribers[order_id].add(queue)
        return queue
 
    async def unsubscribe(self, order_id: str, queue: asyncio.Queue) -> None:
        async with self._lock:
            self._subscribers[order_id].discard(queue)
            if not self._subscribers[order_id]:
                self._subscribers.pop(order_id, None)
 
    async def publish(self, order_id: str, event: dict) -> None:
        async with self._lock:
            queues = list(self._subscribers.get(order_id, ()))
        for queue in queues:
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                logger.warning("ws_queue_full", order_id=order_id)
 
 
# Shared singleton — attached to app.state at startup for testability.
hub = OrderStatusHub()
 
 
@router.websocket("/ws/orders/{order_id}")
async def order_status_stream(websocket: WebSocket, order_id: str) -> None:
    """Stream order status updates to a connected client."""

    try:
        order_uuid = str(uuid.UUID(order_id))
    except ValueError:
        await websocket.close(code=1008)
        return

    await websocket.accept()
    queue = await hub.subscribe(order_uuid)
    logger.info("ws_subscribed", order_id=order_uuid)
    try:
        while True:
            event = await queue.get()
            await websocket.send_text(json.dumps(event))
    except WebSocketDisconnect:
        logger.info("ws_disconnected", order_id=order_uuid)
    finally:
        await hub.unsubscribe(order_uuid, queue)







