"""initial orders schema — orders, order_items, outbox_events
 
Revision ID: 001_initial_orders
Revises:
Create Date: 2024-06-01 00:00:00 UTC
"""
 
from __future__ import annotations
 
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql
 
revision = "001_initial_orders"
down_revision = None
branch_labels = None
depends_on = None
 
 
def upgrade() -> None:
    order_status = sa.Enum(
        "PENDING", "VALIDATED", "PAID", "FULFILLED", "FAILED", "CANCELLED",
        name="order_status",
        create_type=True,
    )
 
    op.create_table(
        "orders",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("customer_id", sa.String(length=64), nullable=False),
        sa.Column("status", order_status, server_default="PENDING", nullable=False),
        sa.Column("total_amount_cents", sa.BigInteger, nullable=False),
        sa.Column("currency", sa.String(3), server_default="EUR", nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=False, unique=True),
        sa.Column("correlation_id", sa.String(64), nullable=False),
        sa.Column("failure_reason", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_orders_customer_status", "orders", ["customer_id", "status"])
    op.create_index("ix_orders_correlation_id", "orders", ["correlation_id"])
 
    op.create_table(
        "order_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "order_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("orders.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("sku", sa.String(64), nullable=False),
        sa.Column("name", sa.String(256), nullable=False),
        sa.Column("quantity", sa.Integer, nullable=False),
        sa.Column("unit_price_cents", sa.BigInteger, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_order_items_order_id", "order_items", ["order_id"])
 
    op.create_table(
        "outbox_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("aggregate_type", sa.String(64), nullable=False),
        sa.Column("aggregate_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.String(128), nullable=False),
        sa.Column("version", sa.Integer, server_default="1", nullable=False),
        sa.Column("payload", sa.dialects.postgresql.JSONB, nullable=False),
        sa.Column("topic", sa.String(128), nullable=False),
        sa.Column("schema_name", sa.String(128), nullable=False),
        sa.Column("trace_id", sa.Text, nullable=True),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_outbox_aggregate_type", "outbox_events", ["aggregate_type"])
    op.create_index("ix_outbox_created_at", "outbox_events", ["created_at"])
    op.create_index(
        "ix_outbox_pending",
        "outbox_events",
        ["processed_at"],
        postgresql_where=sa.text("processed_at IS NULL"),
    )
 
 
def downgrade() -> None:
    op.drop_index("ix_outbox_pending", table_name="outbox_events")
    op.drop_index("ix_outbox_created_at", table_name="outbox_events")
    op.drop_index("ix_outbox_aggregate_type", table_name="outbox_events")
    op.drop_table("outbox_events")
    op.drop_index("ix_order_items_order_id", table_name="order_items")
    op.drop_table("order_items")
    op.drop_index("ix_orders_correlation_id", table_name="orders")
    op.drop_index("ix_orders_customer_status", table_name="orders")
    op.drop_table("orders")
    op.execute("DROP TYPE order_status")
 
 
 
 
 
 



