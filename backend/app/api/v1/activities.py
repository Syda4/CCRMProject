"""Follow-Up Activities timeline and completion REST endpoints."""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user, require_permission
from app.core.scope import assert_college_in_scope, get_scoped_college_ids
from app.models.college import College
from app.models.enquiry import FollowUpActivity
from app.models.enums import ActivityStatus, AuditAction
from app.models.user import User
from app.schemas.enquiry import (
    ActivityCompleteRequest,
    ActivityCreate,
    ActivityListResponse,
    ActivityRead,
    ActivityReopenRequest,
)
from app.services.audit import record_audit_log
from app.services.crud_helpers import get_active_or_404, json_safe_value
from app.services.signals import restore_college_touch, upsert_college_touch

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
    allowed_ids = await get_scoped_college_ids(db, _user)
    if allowed_ids is not None and not allowed_ids:
        return ActivityListResponse(items=[], total=0, limit=limit, offset=offset)

    filters = [FollowUpActivity.deleted_at.is_(None)]
    if allowed_ids is not None:
        filters.append(FollowUpActivity.college_id.in_(allowed_ids))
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
    actor: Annotated[User, Depends(require_permission("activities:write"))],
) -> FollowUpActivity:
    """Log or schedule a follow-up activity anchored to a partner college."""
    await assert_college_in_scope(db, actor, payload.college_id)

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
    actor: Annotated[User, Depends(require_permission("activities:write"))],
) -> ActivityRead:
    """Mark a scheduled follow-up activity as completed and optionally refresh college Academic Pulse."""
    activity = await get_active_or_404(db, FollowUpActivity, activity_id, "Activity not found")
    college = await assert_college_in_scope(db, actor, activity.college_id)
    old_status = activity.status
    activity.status = ActivityStatus.COMPLETED.value
    activity.outcome = payload.outcome.value
    activity.completed_at = datetime.now(UTC)
    if payload.notes is not None:
        activity.notes = payload.notes
    if payload.next_follow_up_at is not None:
        activity.next_follow_up_at = payload.next_follow_up_at

    pulse_refreshed = False
    previous_touch: str | None = None
    if payload.refresh_pulse:
        previous_touch = upsert_college_touch(college, activity.completed_at)
        pulse_refreshed = True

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
                    "pulse_refreshed": pulse_refreshed,
                }
            ),
        },
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await db.refresh(activity)
    result = ActivityRead.model_validate(activity).model_dump()
    result["pulse_refreshed"] = pulse_refreshed
    result["previous_college_touch_at"] = previous_touch
    return ActivityRead(**result)


@router.post("/{activity_id}/reopen", response_model=ActivityRead)
async def reopen_activity(
    activity_id: UUID,
    payload: ActivityReopenRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[User, Depends(require_permission("activities:write"))],
) -> FollowUpActivity:
    """Revert a completed follow-up activity back to scheduled (supports one-click undo)."""
    activity = await get_active_or_404(db, FollowUpActivity, activity_id, "Activity not found")
    college = await assert_college_in_scope(db, actor, activity.college_id)
    old_status = activity.status
    activity.status = ActivityStatus.SCHEDULED.value
    activity.completed_at = None
    activity.outcome = None
    if payload.previous_college_touch_at is not None:
        restore_college_touch(college, payload.previous_college_touch_at)
    await record_audit_log(
        db,
        actor_id=actor.id,
        entity_type="follow_up_activity",
        entity_id=activity.id,
        action=AuditAction.STATUS_CHANGE,
        diff_payload={"before": {"status": old_status}, "after": {"status": activity.status}},
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await db.refresh(activity)
    return activity


@router.delete("/{activity_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_activity(
    activity_id: UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[User, Depends(require_permission("activities:delete"))],
) -> None:
    """Soft-delete a follow-up activity (admin only)."""
    activity = await get_active_or_404(db, FollowUpActivity, activity_id, "Activity not found")
    await assert_college_in_scope(db, actor, activity.college_id)
    activity.soft_delete()
    await record_audit_log(
        db,
        actor_id=actor.id,
        entity_type="follow_up_activity",
        entity_id=activity.id,
        action=AuditAction.DELETE,
        diff_payload={"before": {"subject": activity.subject, "deleted_at": None}},
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
