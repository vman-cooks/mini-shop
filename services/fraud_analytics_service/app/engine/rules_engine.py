"""Fraud rules engine — velocity and amount checks over Redis.
 
Each rule evaluates a payment event against counters kept in Redis
(rate-limited sliding windows). Hits contribute to a composite risk score.
"""
 
from __future__ import annotations
 
import time
from dataclasses import dataclass
 
import structlog
from redis import asyncio as aioredis
 
from shared.core.config import Settings
 
logger = structlog.get_logger(__name__)
 
 
@dataclass
class RuleContext:
    event: dict
    customer_id: str
    amount_cents: int
    currency: str
 
 
@dataclass
class RuleHit:
    rule: str
    score: int
    detail: str
 
 
def _now_ms() -> int:
    return int(time.time() * 1000)
 
 
class VelocityRule:
    """Per-customer N paid events within TTL window."""
 
    name = "velocity_5m"
    max_count = 5
    window_seconds = 300
    score = 40
 
    def __init__(self, redis: aioredis.Redis) -> None:
        self._redis = redis
 
    async def check(self, ctx: RuleContext) -> RuleHit | None:
        key = f"fraud:velocity:{ctx.customer_id}"
        now = _now_ms()
        cutoff = now - self.window_seconds * 1000
        async with self._redis.pipeline() as pipe:
            pipe.zremrangebyscore(key, 0, cutoff)
            pipe.zcard(key)
            pipe.zadd(key, {str(now): now})
            pipe.expire(key, self.window_seconds * 2)
            results = await pipe.execute()
        count = int(results[1]) + 1  # include the just-added request
        if count >= self.max_count:
            return RuleHit(
                rule=self.name,
                score=self.score,
                detail=f"{count} payments in {self.window_seconds}s",
            )
        return None
 
 
class HighAmountRule:
    """Amount above an absolute threshold."""

    name = "high_amount"
    threshold_cents = 100_000  # 1000 units of currency
    score = 30

    def __init__(self, redis: aioredis.Redis) -> None:  # noqa: ARG002 - uniform ctor
        self._redis = redis

    async def check(self, ctx: RuleContext) -> RuleHit | None:
        if ctx.amount_cents >= self.threshold_cents:
            return RuleHit(
                rule=self.name,
                score=self.score,
                detail=f"amount_cents={ctx.amount_cents}",
            )
        return None


class BurstRule:
    """Short sequence of micro-payments (possible card probing)."""

    name = "burst_10s"
    window_seconds = 10
    max_count = 3
    score = 25

    def __init__(self, redis: aioredis.Redis) -> None:
        self._redis = redis

    async def check(self, ctx: RuleContext) -> RuleHit | None:
        key = f"fraud:burst:{ctx.customer_id}"
        now = _now_ms()
        cutoff = now - self.window_seconds * 1000
        async with self._redis.pipeline() as pipe:
            pipe.zremrangebyscore(key, 0, cutoff)
            pipe.zcard(key)
            pipe.zadd(key, {str(now): now})
            pipe.expire(key, self.window_seconds * 2)
            results = await pipe.execute()
        count = int(results[1]) + 1
        if count >= self.max_count:
            return RuleHit(
                rule=self.name,
                score=self.score,
                detail=f"{count} payments in {self.window_seconds}s",
            )
        return None


class RulesEngine:
    """Collects rule hits and aggregates a composite score."""

    def __init__(self, settings: Settings) -> None:
        self._redis = aioredis.Redis.from_url(settings.redis_url, decode_responses=True)
        self._rules = [VelocityRule(self._redis), HighAmountRule(self._redis), BurstRule(self._redis)]

    async def evaluate(self, event: dict) -> tuple[int, list[RuleHit]]:
        ctx = RuleContext(
            event=event,
            customer_id=event["customer_id"],
            amount_cents=int(event["amount_cents"]),
            currency=event["currency"],
        )
        hits: list[RuleHit] = []
        for rule in self._rules:
            hit = await rule.check(ctx)
            if hit is not None:
                hits.append(hit)
        risk_score = min(100, sum(hit.score for hit in hits))
        return risk_score, hits






