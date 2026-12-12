"""FastAPI application entrypoint for CCRM."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1 import api_v1_router
from app.core.config import get_settings
from app.core.database import get_db
from app.core.logging import configure_logging
from app.core.redis import ping_redis
from app.schemas.common import HealthResponse

configure_logging()
settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="Centralized College Corporate Relationship Management System (CCRM) API",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_v1_router)


@app.get("/health", response_model=HealthResponse, tags=["system"])
async def health_check(db: Annotated[AsyncSession, Depends(get_db)]) -> HealthResponse:
    """Verify PostgreSQL 16 and Redis connectivity."""
    db_status = "ok"
    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        db_status = "error"

    redis_ok = await ping_redis()
    redis_status = "ok" if redis_ok else "error"
    overall = "ok" if db_status == "ok" and redis_status == "ok" else "degraded"

    return HealthResponse(
        status=overall,
        database=db_status,
        redis=redis_status,
        timestamp=datetime.now(UTC),
    )
