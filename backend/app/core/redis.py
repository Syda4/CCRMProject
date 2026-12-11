"""Async Redis client helper for health checks and caching."""

import redis.asyncio as aioredis

from app.core.config import get_settings


def create_redis_client() -> aioredis.Redis:
    """Create an async Redis client from configured REDIS_URL."""
    settings = get_settings()
    return aioredis.from_url(settings.redis_url, decode_responses=True)


async def ping_redis() -> bool:
    """Return True if Redis responds to PING."""
    client = create_redis_client()
    try:
        return bool(await client.ping())
    except Exception:
        return False
    finally:
        await client.aclose()
