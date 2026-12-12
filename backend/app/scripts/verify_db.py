"""Verify that all 16 CCRM tables exist in PostgreSQL 16 and check Redis ping."""

import asyncio

from sqlalchemy import text

from app.core.database import AsyncSessionLocal
from app.core.redis import ping_redis
from app.models import Base


async def verify() -> None:
    """Inspect pg_tables for expected CCRM tables and verify Redis."""
    expected = set(Base.metadata.tables.keys())
    async with AsyncSessionLocal() as session:
        rows = (
            await session.execute(
                text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
            )
        ).scalars().all()
    present = set(rows)
    missing = sorted(expected - present)
    redis_ok = await ping_redis()

    print(f"Tables found in public schema: {len(present & expected)}/{len(expected)}")
    if missing:
        print(f"Missing tables: {missing}")
    else:
        print("All 16 CCRM core tables verified.")
    print(f"Redis ping: {'ok' if redis_ok else 'unreachable'}")


if __name__ == "__main__":
    asyncio.run(verify())
