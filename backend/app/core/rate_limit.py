"""Redis sliding-window rate limiter dependency with graceful fail-open fallback."""

import logging
from collections.abc import Callable

from fastapi import HTTPException, Request, status

from app.core.redis import create_redis_client

logger = logging.getLogger(__name__)


def rate_limit(max_requests: int = 120, window_seconds: int = 60) -> Callable[..., None]:
    """Dependency enforcing per-IP fixed-window limits backed by Redis."""

    async def _limiter(request: Request) -> None:
        client_ip = request.client.host if request.client else "unknown"
        key = f"ccrm:ratelimit:{request.url.path}:{client_ip}"
        client = create_redis_client()
        try:
            pipe = client.pipeline()
            pipe.incr(key)
            pipe.ttl(key)
            count, ttl = await pipe.execute()
            if ttl == -1:
                await client.expire(key, window_seconds)
            if count > max_requests:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Rate limit exceeded. Please retry shortly.",
                )
        except HTTPException:
            raise
        except Exception as exc:
            # Fail-open if Redis is temporarily unavailable
            logger.warning("Rate limiter bypassed (Redis unavailable: %s)", type(exc).__name__)
            return None
        finally:
            await client.aclose()

    return _limiter
