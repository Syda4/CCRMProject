"""Students directory and profile REST endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user, require_permission
from app.core.scope import assert_college_in_scope, get_scoped_college_ids
from app.models.college import College
from app.models.enums import AuditAction
from app.models.event import Student
from app.models.user import User
from app.schemas.event import StudentCreate, StudentListResponse, StudentRead, StudentUpdate
from app.services.audit import record_audit_log
from app.services.crud_helpers import (
    apply_updates_and_diff,
    get_active_or_404,
    json_safe_value,
    verify_department_belongs_to_college,
)

router = APIRouter(prefix="/students", tags=["students"])


@router.get("", response_model=StudentListResponse)
async def list_students(
    db: Annotated[AsyncSession, Depends(get_db)],
    _user: Annotated[User, Depends(get_current_user)],
    college_id: UUID | None = Query(default=None),
    department_id: UUID | None = Query(default=None),
    graduation_year: int | None = Query(default=None),
    skill: str | None = Query(default=None),
    q: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> StudentListResponse:
    """List active student profiles with college, batch, JSONB skill, and search filters."""
    allowed_ids = await get_scoped_college_ids(db, _user)
    if allowed_ids is not None and not allowed_ids:
        return StudentListResponse(items=[], total=0, limit=limit, offset=offset)

    filters = [Student.deleted_at.is_(None)]
    if allowed_ids is not None:
        filters.append(Student.college_id.in_(allowed_ids))
    if college_id is not None:
        filters.append(Student.college_id == college_id)
    if department_id is not None:
        filters.append(Student.department_id == department_id)
    if graduation_year is not None:
        filters.append(Student.graduation_year == graduation_year)
    if skill:
        filters.append(Student.skills.contains([skill]))
    if q:
        pattern = f"%{q.strip()}%"
        filters.append(
            or_(
                Student.full_name.ilike(pattern),
                Student.email.ilike(pattern),
                Student.roll_number.ilike(pattern),
            )
        )

    total = (await db.execute(select(func.count()).select_from(Student).where(*filters))).scalar_one()
    rows = (
        await db.execute(
            select(Student).where(*filters).order_by(Student.created_at.desc()).limit(limit).offset(offset)
        )
    ).scalars().all()

    return StudentListResponse(
        items=[StudentRead.model_validate(s) for s in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=StudentRead, status_code=status.HTTP_201_CREATED)
async def create_student(
    payload: StudentCreate,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[User, Depends(require_permission("students:write"))],
) -> Student:
    """Create a student profile enforcing active (college_id, roll_number) and email uniqueness."""
    await assert_college_in_scope(db, actor, payload.college_id)
    await verify_department_belongs_to_college(db, payload.college_id, payload.department_id)

    dup = await db.execute(
        select(Student).where(
            Student.college_id == payload.college_id,
            Student.deleted_at.is_(None),
            or_(Student.roll_number == payload.roll_number, Student.email == payload.email),
        )
    )
    if dup.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Student with this roll_number or email already exists for the college",
        )

    student = Student(
        college_id=payload.college_id,
        department_id=payload.department_id,
        roll_number=payload.roll_number,
        full_name=payload.full_name,
        email=payload.email,
        phone=payload.phone,
        graduation_year=payload.graduation_year,
        cgpa=payload.cgpa,
        skills=payload.skills,
        profile_meta=payload.profile_meta,
    )
    db.add(student)
    await db.flush()

    await record_audit_log(
        db,
        actor_id=actor.id,
        entity_type="student",
        entity_id=student.id,
        action=AuditAction.CREATE,
        diff_payload={"after": json_safe_value({"college_id": student.college_id, "roll_number": student.roll_number})},
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await db.refresh(student)
    return student


@router.get("/{student_id}", response_model=StudentRead)
async def get_student(
    student_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
) -> Student:
    """Retrieve a single active student profile."""
    student = await get_active_or_404(db, Student, student_id, "Student not found")
    await assert_college_in_scope(db, user, student.college_id)
    return student


@router.patch("/{student_id}", response_model=StudentRead)
async def update_student(
    student_id: UUID,
    payload: StudentUpdate,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[User, Depends(require_permission("students:write"))],
) -> Student:
    """Update student academic profile or skill tags."""
    student = await get_active_or_404(db, Student, student_id, "Student not found")
    await assert_college_in_scope(db, actor, student.college_id)
    updates = payload.model_dump(exclude_unset=True)
    if "department_id" in updates:
        await verify_department_belongs_to_college(db, student.college_id, updates["department_id"])
    before, after = apply_updates_and_diff(student, updates)
    if after:
        await record_audit_log(
            db,
            actor_id=actor.id,
            entity_type="student",
            entity_id=student.id,
            action=AuditAction.UPDATE,
            diff_payload={"before": before, "after": after},
            ip_address=request.client.host if request.client else None,
        )
    await db.commit()
    await db.refresh(student)
    return student


@router.delete("/{student_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_student(
    student_id: UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[User, Depends(require_permission("students:delete"))],
) -> None:
    """Soft-delete a student profile (admin only)."""
    student = await get_active_or_404(db, Student, student_id, "Student not found")
    await assert_college_in_scope(db, actor, student.college_id)
    student.soft_delete()
    await record_audit_log(
        db,
        actor_id=actor.id,
        entity_type="student",
        entity_id=student.id,
        action=AuditAction.DELETE,
        diff_payload={"before": {"roll_number": student.roll_number, "deleted_at": None}},
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
