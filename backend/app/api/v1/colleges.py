"""Colleges and Departments REST endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user, require_roles
from app.models.college import College, Department
from app.models.enums import AuditAction, CollegeStatus, CollegeTier, CollegeType, UserRole
from app.models.user import User
from app.schemas.college import (
    CollegeCreate,
    CollegeListResponse,
    CollegeRead,
    CollegeUpdate,
    DepartmentCreate,
    DepartmentRead,
)
from app.services.audit import record_audit_log
from app.services.crud_helpers import apply_updates_and_diff, get_active_or_404, json_safe_value

router = APIRouter(prefix="/colleges", tags=["colleges"])


@router.get("", response_model=CollegeListResponse)
async def list_colleges(
    db: Annotated[AsyncSession, Depends(get_db)],
    _user: Annotated[User, Depends(get_current_user)],
    tier: CollegeTier | None = Query(default=None),
    college_status: CollegeStatus | None = Query(default=None, alias="status"),
    college_type: CollegeType | None = Query(default=None),
    country: str | None = Query(default=None),
    state: str | None = Query(default=None),
    city: str | None = Query(default=None),
    naac_grade: str | None = Query(default=None),
    q: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> CollegeListResponse:
    """List active partner colleges with relational, geo, and JSONB filters."""
    filters = [College.deleted_at.is_(None)]
    if tier is not None:
        filters.append(College.tier == tier.value)
    if college_status is not None:
        filters.append(College.status == college_status.value)
    if college_type is not None:
        filters.append(College.college_type == college_type.value)
    if country:
        filters.append(College.country == country)
    if state:
        filters.append(College.state == state)
    if city:
        filters.append(College.city == city)
    if naac_grade:
        filters.append(College.accreditation_meta["naac_grade"].astext == naac_grade)
    if q:
        pattern = f"%{q.strip()}%"
        filters.append(or_(College.name.ilike(pattern), College.code.ilike(pattern)))

    total = (await db.execute(select(func.count()).select_from(College).where(*filters))).scalar_one()
    rows = (
        await db.execute(
            select(College).where(*filters).order_by(College.created_at.desc()).limit(limit).offset(offset)
        )
    ).scalars().all()

    return CollegeListResponse(
        items=[CollegeRead.model_validate(c) for c in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=CollegeRead, status_code=status.HTTP_201_CREATED)
async def create_college(
    payload: CollegeCreate,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.PARTNERSHIP_MANAGER))],
) -> College:
    """Create a new college partnership account."""
    existing = await db.execute(select(College).where(College.code == payload.code))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"College with code '{payload.code}' already exists",
        )

    college = College(
        name=payload.name,
        code=payload.code,
        college_type=payload.college_type.value,
        tier=payload.tier.value,
        status=payload.status.value,
        city=payload.city,
        state=payload.state,
        country=payload.country,
        website=payload.website,
        accreditation_meta=payload.accreditation_meta,
        account_owner_id=payload.account_owner_id or actor.id,
    )
    db.add(college)
    await db.flush()

    await record_audit_log(
        db,
        actor_id=actor.id,
        entity_type="college",
        entity_id=college.id,
        action=AuditAction.CREATE,
        diff_payload={"after": json_safe_value({"name": college.name, "code": college.code, "tier": college.tier})},
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await db.refresh(college)
    return college


@router.get("/{college_id}", response_model=CollegeRead)
async def get_college(
    college_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    _user: Annotated[User, Depends(get_current_user)],
) -> College:
    """Retrieve a single active college partnership account."""
    return await get_active_or_404(db, College, college_id, "College not found")


@router.patch("/{college_id}", response_model=CollegeRead)
async def update_college(
    college_id: UUID,
    payload: CollegeUpdate,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.PARTNERSHIP_MANAGER))],
) -> College:
    """Update college metadata, tier, status, or owner."""
    college = await get_active_or_404(db, College, college_id, "College not found")
    before, after = apply_updates_and_diff(college, payload.model_dump(exclude_unset=True))
    if after:
        action = AuditAction.STATUS_CHANGE if "status" in after else AuditAction.UPDATE
        await record_audit_log(
            db,
            actor_id=actor.id,
            entity_type="college",
            entity_id=college.id,
            action=action,
            diff_payload={"before": before, "after": after},
            ip_address=request.client.host if request.client else None,
        )
    await db.commit()
    await db.refresh(college)
    return college


@router.delete("/{college_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_college(
    college_id: UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.PARTNERSHIP_MANAGER))],
) -> None:
    """Soft-delete a college partnership account."""
    college = await get_active_or_404(db, College, college_id, "College not found")
    college.soft_delete()
    await record_audit_log(
        db,
        actor_id=actor.id,
        entity_type="college",
        entity_id=college.id,
        action=AuditAction.DELETE,
        diff_payload={"before": {"code": college.code, "deleted_at": None}},
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()


@router.get("/{college_id}/departments", response_model=list[DepartmentRead])
async def list_departments(
    college_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    _user: Annotated[User, Depends(get_current_user)],
) -> list[Department]:
    """List academic departments belonging to a college."""
    await get_active_or_404(db, College, college_id, "College not found")
    rows = (
        await db.execute(select(Department).where(Department.college_id == college_id).order_by(Department.name))
    ).scalars().all()
    return list(rows)


@router.post("/{college_id}/departments", response_model=DepartmentRead, status_code=status.HTTP_201_CREATED)
async def create_department(
    college_id: UUID,
    payload: DepartmentCreate,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[
        User,
        Depends(require_roles(UserRole.ADMIN, UserRole.PARTNERSHIP_MANAGER, UserRole.COORDINATOR)),
    ],
) -> Department:
    """Add an academic department to a partner college."""
    await get_active_or_404(db, College, college_id, "College not found")
    existing = await db.execute(
        select(Department).where(Department.college_id == college_id, Department.name == payload.name)
    )
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Department '{payload.name}' already exists for this college",
        )

    dept = Department(
        college_id=college_id,
        name=payload.name,
        student_strength=payload.student_strength,
        metadata_=payload.metadata,
    )
    db.add(dept)
    await db.flush()

    await record_audit_log(
        db,
        actor_id=actor.id,
        entity_type="department",
        entity_id=dept.id,
        action=AuditAction.CREATE,
        diff_payload={"after": {"college_id": str(college_id), "name": dept.name}},
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await db.refresh(dept)
    return dept
