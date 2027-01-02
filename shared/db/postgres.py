"""SQLAlchemy 2.0 async engine / session management.
 
One module-level engine per process is shared across services (services run in
separate containers, so this is fine). Pools are tuned conservatively; PgBouncer
in front of Postgres absorbs burst traffic in production.
"""
 
from __future__ import annotations
 
from typing import AsyncIterator
 
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
 
_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None
 
 
def get_engine(
    dsn: str,
    *,
    pool_size: int = 10,
    max_overflow: int = 20,
    pool_timeout: int = 30,
    pool_pre_ping: bool = True,
) -> AsyncEngine:
    """Create (or return) the process-wide async engine."""
 
    global _engine
    if _engine is None:
        _engine = create_async_engine(
            dsn,
            pool_size=pool_size,
            max_overflow=max_overflow,
            pool_timeout=pool_timeout,
            pool_pre_ping=pool_pre_ping,
            echo=False,
        )
    return _engine
 
 
def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Return the shared session factory (engine must exist)."""
 
    global _session_factory
    if _session_factory is None:
        if _engine is None:
            raise RuntimeError("engine not initialised — call get_engine() first")
        _session_factory = async_sessionmaker(
            _engine,
            class_=AsyncSession,
            expire_on_commit=False,
        )
    return _session_factory
 
 
async def session_scope() -> AsyncIterator[AsyncSession]:  # noqa: ANN201
    """Async context manager yielding a session with begin/rollback semantics.
 
    Usage:
        async with session_scope() as session: ...
    """
 
    factory = get_session_factory()
    session = factory()
    try:
        async with session:
            async with session.begin():
                yield session
    except BaseException:
        await session.rollback()
        raise
    finally:
        await session.close()
 
 
async def dispose_engine() -> None:
    """Gracefully dispose the shared engine (used in shutdown/tests)."""

    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
    _engine = None
    _session_factory = None









