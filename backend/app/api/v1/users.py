"""Admin & manager user directory and RBAC management endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_roles
from app.models.enums import AuditAction, UserRole
from app.models.user import User
from app.schemas.auth import UserListResponse, UserRead, UserUpdate
from app.services.audit import record_audit_log

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=UserListResponse)
async def list_users(
    db: Annotated[AsyncSession, Depends(get_db)],
    _actor: Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.PARTNERSHIP_MANAGER))],
    role: UserRole | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> UserListResponse:
    """List internal users with optional role/active filters."""
    stmt = select(User)
    count_stmt = select(func.count()).select_from(User)

    if role is not None:
        stmt = stmt.where(User.role == role.value)
        count_stmt = count_stmt.where(User.role == role.value)
    if is_active is not None:
        stmt = stmt.where(User.is_active == is_active)
        count_stmt = count_stmt.where(User.is_active == is_active)

    total = (await db.execute(count_stmt)).scalar_one()
    rows = (
        await db.execute(stmt.order_by(User.created_at.desc()).limit(limit).offset(offset))
    ).scalars().all()

    return UserListResponse(
        items=[UserRead.model_validate(u) for u in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.patch("/{user_id}", response_model=UserRead)
async def update_user(
    user_id: UUID,
    payload: UserUpdate,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    admin_user: Annotated[User, Depends(require_roles(UserRole.ADMIN))],
) -> User:
    """Update a user's role, region scope, full name, or active status (admin only)."""
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    before: dict[str, object] = {}
    after: dict[str, object] = {}
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        serialized = value.value if hasattr(value, "value") else value
        current_val = getattr(user, field)
        if current_val != serialized:
            before[field] = current_val
            after[field] = serialized
            setattr(user, field, serialized)

    if after:
        await record_audit_log(
            db,
            actor_id=admin_user.id,
            entity_type="user",
            entity_id=user.id,
            action=AuditAction.UPDATE,
            diff_payload={"before": before, "after": after},
            ip_address=request.client.host if request.client else None,
        )

    await db.commit()
    await db.refresh(user)
    return user
