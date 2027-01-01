"""Order-service ORM models.
 
Import both models here so SQLAlchemy's registry can resolve the
relationship strings ("OrderItem" / "Order").
"""
 
from services.order_service.app.models.order import Order, OrderStatus
from services.order_service.app.models.order_item import OrderItem
 
__all__ = ["Order", "OrderItem", "OrderStatus"]
 
 
 
 
 
 
 
 
 