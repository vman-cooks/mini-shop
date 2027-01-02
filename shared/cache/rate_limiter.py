"""Sliding-window rate limiter backed by Redis sorted sets + Lua.
 
Each client (user / api key / IP) is tracked in a ZSET keyed by a windowed
identifier (`rl:<scope>:<key>`). Members are micro-timestamps; the Lua script
safely evicts expired members, checks capacity, and adds the current request
in one atomic round-trip.
"""
 
from __future__ import annotations
 
import structlog
from redis import asyncio as aioredis
 
logger = structlog.get_logger(__name__)
 
_SLIDING_WINDOW_LUA = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
local ahead = tonumber(ARGV[4]) or 0
 
-- Trim expired entries (older than now - window).
redis.call("ZREMRANGEBYSCORE", key, "-inf", now - window)
 
local count = redis.call("ZCARD", key)
if count < limit then
  -- Add current request. Use the caller's microtime as member AND score.
  redis.call("ZADD", key, now, now)
  -- Keep buckets bounded even for hour-long windows.
  redis.call("PEXPIRE", key, window * 2)
  return {1, limit - count - 1}
else
  -- Compute how long until the oldest entry expires.
  local oldest = redis.call("ZRANGE", key, 0, 0, "WITHSCORES")
  local reset_at = oldest[2] or now
  local retry_after_ms = (reset_at + window) - now
  return {0, math.max(0, retry_after_ms)}
end
"""
 
 
class RateLimiter:
    """Async sliding-window limiter.
 
    Args:
        redis: redis client
        limit: max requests per window
        window_ms: window size in milliseconds
        burst: optional burst allowance beyond `limit`
    """
 
    def __init__(
        self,
        redis: aioredis.Redis,
        *,
        limit: int,
        window_ms: int,
        burst: int = 0,
    ) -> None:
        self._redis = redis
        self._limit = limit + burst
        self._window_ms = window_ms
        self._sha: str | None = None
 
    async def _script_sha(self) -> str:
        if self._sha is None:
            self._sha = await self._redis.script_load(_SLIDING_WINDOW_LUA)
        return self._sha
 
    async def allow(self, key: str) -> tuple[bool, int]:
        """Report (allowed, retry_after_ms). `retry_after_ms` is 0 if allowed."""
 
        sha = await self._script_sha()
        redis_key = f"rl:{key}"
        now_ms = await self._now_ms()
        result = await self._redis.evalsha(sha, 1, redis_key, now_ms, self._window_ms, self._limit)
        allowed = bool(result[0])
        retry_after = int(result[1])
        if allowed:
            logger.debug("rate_allowed", key=key, remaining=retry_after)
        else:
            logger.info("rate_limited", key=key, retry_after_ms=retry_after)
        return allowed, retry_after
 
    async def _now_ms(self) -> int:
        time = await self._redis.time()
        seconds, micros = int(time[0]), int(time[1])
        return seconds * 1000 + micros // 1000
 
 
 
 
 
 




