"""Alembic env.py for the order service migrations.
 
Reads the DSN from runtime Settings (env-driven) and wires the shared +
service-specific models as the target metadata.
"""
 
from __future__ import annotations
 
import asyncio
import os
import sys
 
from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config
 
# Make repo root importable
HERE = os.path.abspath(os.path.dirname(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "..")))
 
# Import the model package for its side-effect: all tables get registered
# on shared.db.base_model.Base (which Alembic's target_metadata reads).
from services.order_service.app import models as _models  # noqa: E402, F401
from shared.core.config import Settings  # noqa: E402
from shared.db.base_model import Base  # noqa: E402
 
config = context.config
 
 
def get_url() -> str:
    settings = Settings()
    return settings.postgres_dsn("orderdb")
 
 
config_section = config.get_section(config.config_ini_section, {}) or {}
 
 
def run_migrations_offline() -> None:
    context.configure(
        url=get_url(),
        target_metadata=Base.metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()
 
 
def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()
 
 
async def run_async_migrations() -> None:
    cfg = {"sqlalchemy.url": get_url()}
    engine = async_engine_from_config(
        {**cfg},
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with engine.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await engine.dispose()
 
 
if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_async_migrations())
 
 




