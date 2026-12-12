"""Follow-Up Activities timeline and completion REST endpoints."""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user, require_roles
from app.models.college import College
from app.models.enquiry import FollowUpActivity
from app.models.enums import ActivityStatus, AuditAction, UserRole
from app.models.user import User
from app.schemas.enquiry import (
    ActivityCompleteRequest,
    ActivityCreate,
    ActivityListResponse,
    ActivityRead,
)
from app.services.audit import record_audit_log
from app.services.crud_helpers import get_active_or_404, json_safe_value

router = APIRouter(prefix="/activities", tags=["activities"])


@router.get("", response_model=ActivityListResponse)
async def list_activities(
    db: Annotated[AsyncSession, Depends(get_db)],
    _user: Annotated[User, Depends(get_current_user)],
    college_id: UUID | None = Query(default=None),
    owner_id: UUID | None = Query(default=None),
    enquiry_id: UUID | None = Query(default=None),
    mou_id: UUID | None = Query(default=None),
    activity_status: ActivityStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> ActivityListResponse:
    """List active follow-up activities for timeline and schedule views."""
    filters = [FollowUpActivity.deleted_at.is_(None)]
    if college_id is not None:
        filters.append(FollowUpActivity.college_id == college_id)
    if owner_id is not None:
        filters.append(FollowUpActivity.owner_id == owner_id)
    if enquiry_id is not None:
        filters.append(FollowUpActivity.enquiry_id == enquiry_id)
    if mou_id is not None:
        filters.append(FollowUpActivity.mou_id == mou_id)
    if activity_status is not None:
        filters.append(FollowUpActivity.status == activity_status.value)

    total = (
        await db.execute(select(func.count()).select_from(FollowUpActivity).where(*filters))
    ).scalar_one()
    rows = (
        await db.execute(
            select(FollowUpActivity)
            .where(*filters)
            .order_by(FollowUpActivity.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
    ).scalars().all()

    return ActivityListResponse(
        items=[ActivityRead.model_validate(a) for a in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=ActivityRead, status_code=status.HTTP_201_CREATED)
async def create_activity(
    payload: ActivityCreate,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[
        User,
        Depends(require_roles(UserRole.ADMIN, UserRole.PARTNERSHIP_MANAGER, UserRole.COORDINATOR)),
    ],
) -> FollowUpActivity:
    """Log or schedule a follow-up activity anchored to a partner college."""
    await get_active_or_404(db, College, payload.college_id, "College not found")

    activity = FollowUpActivity(
        college_id=payload.college_id,
        contact_id=payload.contact_id,
        enquiry_id=payload.enquiry_id,
        mou_id=payload.mou_id,
        event_id=payload.event_id,
        activity_type=payload.activity_type.value,
        subject=payload.subject,
        notes=payload.notes,
        scheduled_at=payload.scheduled_at,
        next_follow_up_at=payload.next_follow_up_at,
        status=ActivityStatus.SCHEDULED.value,
        owner_id=payload.owner_id or actor.id,
    )
    db.add(activity)
    await db.flush()

    await record_audit_log(
        db,
        actor_id=actor.id,
        entity_type="follow_up_activity",
        entity_id=activity.id,
        action=AuditAction.CREATE,
        diff_payload={"after": json_safe_value({"college_id": activity.college_id, "subject": activity.subject})},
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await db.refresh(activity)
    return activity


@router.patch("/{activity_id}/complete", response_model=ActivityRead)
async def complete_activity(
    activity_id: UUID,
    payload: ActivityCompleteRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[
        User,
        Depends(require_roles(UserRole.ADMIN, UserRole.PARTNERSHIP_MANAGER, UserRole.COORDINATOR)),
    ],
) -> FollowUpActivity:
    """Mark a scheduled follow-up activity as completed with outcome and optional next follow-up."""
    activity = await get_active_or_404(db, FollowUpActivity, activity_id, "Activity not found")
    old_status = activity.status
    activity.status = ActivityStatus.COMPLETED.value
    activity.outcome = payload.outcome.value
    activity.completed_at = datetime.now(UTC)
    if payload.notes is not None:
        activity.notes = payload.notes
    if payload.next_follow_up_at is not None:
        activity.next_follow_up_at = payload.next_follow_up_at

    await record_audit_log(
        db,
        actor_id=actor.id,
        entity_type="follow_up_activity",
        entity_id=activity.id,
        action=AuditAction.STATUS_CHANGE,
        diff_payload={
            "before": {"status": old_status},
            "after": json_safe_value(
                {
                    "status": activity.status,
                    "outcome": activity.outcome,
                    "next_follow_up_at": activity.next_follow_up_at,
                }
            ),
        },
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await db.refresh(activity)
    return activity
