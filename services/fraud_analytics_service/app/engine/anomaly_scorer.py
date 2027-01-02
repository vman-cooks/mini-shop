"""Statistical anomaly scorer — amount z-scores per customer.
 
Welford's online algorithm gives us mean/variance without keeping raw
history. A payment whose amount is >3 sigma which customer has never paid
before is a strong anomaly hint.
"""
 
from __future__ import annotations
 
import math
 
import structlog
from redis import asyncio as aioredis
 
from shared.core.config import Settings
 
logger = structlog.get_logger(__name__)
 
 
class WelfordAccumulator:
    """Incremental mean/variance updates."""
 
    __slots__ = ("n", "mean", "m2")
 
    def __init__(self, n: int = 0, mean: float = 0.0, m2: float = 0.0) -> None:
        self.n = n
        self.mean = mean
        self.m2 = m2
 
    def update(self, x: float) -> None:
        self.n += 1
        delta = x - self.mean
        self.mean += delta / self.n
        delta2 = x - self.mean
        self.m2 += delta * delta2
 
    @property
    def variance(self) -> float:
        if self.n < 2:
            return 0.0
        return self.m2 / (self.n - 1)
 
    @property
    def stdev(self) -> float:
        return math.sqrt(self.variance)
 
 
class AnomalyScorer:
    """Anomaly detection using per-customer rolling statistics."""
 
    KEY = "fraud:stats:{customer}"
 
    def __init__(self, settings: Settings) -> None:
        self._redis = aioredis.Redis.from_url(settings.redis_url, decode_responses=True)
 
    async def score(self, event: dict) -> int:
        """0-100 score based on the current z-score."""
 
        customer = event["customer_id"]
        amount = float(event["amount_cents"])
        stats_raw = await self._redis.hgetall(self.KEY.format(customer=customer))
        if stats_raw:
            acc = WelfordAccumulator(
                n=int(stats_raw["n"]),
                mean=float(stats_raw["mean"]),
                m2=float(stats_raw["m2"]),
            )
        else:
            acc = WelfordAccumulator()

        # z-score BEFORE adding the new sample — past behaviour is baseline.
        if acc.n >= 3 and acc.stdev > 0:
            z = (amount - acc.mean) / acc.stdev
            score = min(100, int(abs(z) * 20))
        else:
            score = 0

        acc.update(amount)
        await self._redis.hset(
            self.KEY.format(customer=customer),
            mapping={"n": acc.n, "mean": acc.mean, "m2": acc.m2},
        )
        logger.debug(
            "anomaly_score",
            customer=customer,
            score=score,
            n=acc.n,
        )
        return score






