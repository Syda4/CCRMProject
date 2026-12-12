"""Reusable CRUD, optimistic locking, soft-delete, and diff helpers."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, TypeVar
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.college import Department

ModelT = TypeVar("ModelT")


def json_safe_value(value: Any) -> Any:
    """Convert dates, UUIDs, Decimals, and Enums into JSON-serializable primitives."""
    if hasattr(value, "value"):
        value = value.value
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, (UUID, Decimal)):
        return str(value)
    if isinstance(value, list):
        return [json_safe_value(item) for item in value]
    if isinstance(value, dict):
        return {str(k): json_safe_value(v) for k, v in value.items()}
    return value


async def get_active_or_404(
    db: AsyncSession,
    model: type[ModelT],
    record_id: UUID,
    detail: str,
) -> ModelT:
    """Fetch a non-soft-deleted record by primary key or raise 404."""
    stmt = select(model).where(model.id == record_id)  # type: ignore[attr-defined]
    if hasattr(model, "deleted_at"):
        stmt = stmt.where(model.deleted_at.is_(None))  # type: ignore[attr-defined]
    obj = (await db.execute(stmt)).scalar_one_or_none()
    if obj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=detail)
    return obj


async def verify_department_belongs_to_college(
    db: AsyncSession,
    college_id: UUID,
    department_id: UUID | None,
) -> None:
    """Ensure department_id exists and belongs to college_id."""
    if department_id is None:
        return
    dept = (await db.execute(select(Department).where(Department.id == department_id))).scalar_one_or_none()
    if dept is None or dept.college_id != college_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="department_id does not belong to the specified college",
        )


def check_and_bump_version(entity: Any, expected_version: int) -> None:
    """Verify optimistic concurrency version or raise 409 Conflict, then increment."""
    if entity.version != expected_version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Version conflict: expected version {expected_version}, "
                f"current version is {entity.version}"
            ),
        )
    entity.version += 1


def apply_updates_and_diff(
    entity: Any,
    updates: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Apply partial field updates to an ORM instance and return (before, after) JSON-safe diffs."""
    before: dict[str, Any] = {}
    after: dict[str, Any] = {}
    for field, raw_value in updates.items():
        new_value = raw_value.value if hasattr(raw_value, "value") else raw_value
        current_value = getattr(entity, field)
        if current_value != new_value:
            before[field] = json_safe_value(current_value)
            after[field] = json_safe_value(new_value)
            setattr(entity, field, new_value)
    return before, after
