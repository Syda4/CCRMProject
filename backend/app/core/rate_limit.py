"""Redis sliding-window rate limiter dependency with graceful fail-open fallback."""

from collections.abc import Callable
from fastapi import HTTPException, Request, status

from app.core.redis import create_redis_client


def rate_limit(max_requests: int = 120, window_seconds: int = 60) -> Callable[..., None]:
    """Dependency enforcing per-IP fixed/sliding window limits backed by Redis."""

    async def _limiter(request: Request) -> None:
        client_ip = request.client.host if request.client else "unknown"
        key = f"ccrm:ratelimit:{request.url.path}:{client_ip}"
        client = create_redis_client()
        try:
            count = await client.incr(key)
            if count == 1:
                await client.expire(key, window_seconds)
            if count > max_requests:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Rate limit exceeded. Please retry shortly.",
                )
        except HTTPException:
            raise
        except Exception:
            # Fail-open if Redis is temporarily unavailable
            return None
        finally:
            await client.aclose()

    return _limiter
