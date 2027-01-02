"""Redis client factory supporting standalone, Sentinel and Cluster modes."""
 
from __future__ import annotations
 
import structlog
from redis import asyncio as aioredis
 
from shared.core.config import Settings
 
logger = structlog.get_logger(__name__)
 
 
def build_redis_client(settings: Settings) -> aioredis.Redis:
    """Build a Redis client based on the configured topology.
 
    Priority:
      1. REDIS_CLUSTER_NODES (comma-separated host:port)  -> Redis Cluster
      2. REDIS_SENTINEL_HOSTS + REDIS_SENTINEL_MASTER     -> Sentinel
      3. REDIS_URL                                         -> standalone
    """
 
    if settings.redis_cluster_nodes:
        from redis.asyncio.cluster import ClusterNode, RedisCluster
 
        startup_nodes = [
            ClusterNode(host, int(port))
            for host, port in (
                part.split(":", 1) for part in settings.redis_cluster_nodes.split(",")
            )
        ]
        logger.info("redis_cluster_selected", nodes=settings.redis_cluster_nodes)
        return RedisCluster(
            startup_nodes=startup_nodes,
            decode_responses=True,
        )
 
    if settings.redis_sentinel_hosts:
        from redis.asyncio.sentinel import Sentinel
 
        sentinels = [
            (host, int(port))
            for host, port in (
                part.split(":", 1) for part in settings.redis_sentinel_hosts.split(",")
            )
        ]
        logger.info("redis_sentinel_selected", sentinels=settings.redis_sentinel_hosts)
        guard = Sentinel(sentinels)
        return guard.master_for(
            settings.redis_sentinel_master,
            decode_responses=True,
            client_class=aioredis.Redis,
        )
 
    logger.info("redis_standalone_selected", url=settings.redis_url)
    return aioredis.Redis.from_url(settings.redis_url, decode_responses=True)
 
 
async def close_redis(client: aioredis.Redis) -> None:
    """Gracefully close a shared Redis client."""
 
    await client.aclose()
    logger.info("redis_closed")
 




