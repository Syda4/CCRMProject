"""Shared Pydantic response schemas."""

from datetime import datetime

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Health check response reporting database and Redis connectivity."""

    status: str
    database: str
    redis: str
    timestamp: datetime


class PageMeta(BaseModel):
    """Pagination metadata for list endpoints."""

    total: int
    limit: int
    offset: int
