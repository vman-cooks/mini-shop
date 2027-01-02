"""Distributed mutual exclusion (Redlock-inspired, single-instance safe).
 
The lock uses SET key token PX ttl NX and releases via a Lua script that only
deletes when the holder token matches. Fencing tokens are opaque strings
(uuid4) — callers that write back to a datastore should store the token to
detect stale holders.
"""
 
from __future__ import annotations
 
import asyncio
import uuid
 
import structlog
from redis import asyncio as aioredis
 
logger = structlog.get_logger(__name__)
 
_RELEASE_IF_HOLDER = """
if redis.call("get", KEYS[1]) == ARGV[1] then
  return redis.call("del", KEYS[1])
else
  return 0
end
"""
 
 
class LockTimeoutError(RuntimeError):
    """Failed to acquire the lock within the configured timeout."""
 
 
class DistributedLock:
    """Async context-manager lock.
 
    Usage:
        async with DistributedLock(redis, "order:42", ttl_ms=10_000):
            ...
    """
 
    def __init__(
        self,
        redis: aioredis.Redis,
        key: str,
        ttl_ms: int = 10_000,
        acquire_timeout_ms: int = 5_000,
    ) -> None:
        self._redis = redis
        self._key = key
        self._ttl_ms = ttl_ms
        self._acquire_timeout_ms = acquire_timeout_ms
        self._token: str = uuid.uuid4().hex
        self._acquired = False
 
    async def __aenter__(self) -> "DistributedLock":
        await self.acquire()
        return self
 
    async def __aexit__(self, *exc) -> None:
        await self.release()
 
    @property
    def token(self) -> str:
        return self._token
 
    async def acquire(self) -> None:
        """Acquire the lock or raise LockTimeoutError."""

        deadline = asyncio.get_event_loop().time() + self._acquire_timeout_ms / 1000
        while True:
            ok = await self._try_acquire()
            if ok:
                self._acquired = True
                logger.debug("lock_acquired", key=self._key, token=self._token)
                return
            if asyncio.get_event_loop().time() >= deadline:
                raise LockTimeoutError(f"could not acquire lock {self._key}")
            await asyncio.sleep(0.05)

    async def _try_acquire(self) -> bool:
        return bool(
            await self._redis.set(
                self._key,
                self._token,
                px=self._ttl_ms,
                nx=True,
            )
        )

    async def release(self) -> None:
        """Release the lock if we still hold it."""

        if not self._acquired:
            return
        released = await self._redis.eval(_RELEASE_IF_HOLDER, 1, self._key, self._token)
        if not released:
            logger.warning("lock_release_non_holder", key=self._key)
        self._acquired = False

    async def refresh(self, ttl_ms: int | None = None) -> bool:
        """Refresh expiry (re-set with PX ttl)."""

        ttl = ttl_ms or self._ttl_ms
        current = await self._redis.get(self._key)
        if current != self._token:
            return False
        return bool(await self._redis.expire(self._key, ttl // 1000))








