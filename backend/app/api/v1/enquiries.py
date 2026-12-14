"""Enquiries REST endpoints including one-click conversion to MoU or Event."""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user, require_permission
from app.core.scope import assert_college_in_scope, get_scoped_college_ids
from app.models.college import College
from app.models.enquiry import Enquiry
from app.models.enums import AuditAction, EnquiryStatus, EventStatus, MoUStatus, Priority
from app.models.event import Event
from app.models.mou import MoU, MoUDeliverable
from app.models.user import User
from app.schemas.enquiry import (
    EnquiryConvertToEvent,
    EnquiryConvertToMoU,
    EnquiryCreate,
    EnquiryListResponse,
    EnquiryRead,
    EnquiryUpdate,
)
from app.services.audit import record_audit_log
from app.services.crud_helpers import (
    apply_updates_and_diff,
    check_and_bump_version,
    get_active_or_404,
    json_safe_value,
)
from app.services.signals import apply_ball_in_court_update

router = APIRouter(prefix="/enquiries", tags=["enquiries"])


@router.get("", response_model=EnquiryListResponse)
async def list_enquiries(
    db: Annotated[AsyncSession, Depends(get_db)],
    _user: Annotated[User, Depends(get_current_user)],
    enquiry_status: EnquiryStatus | None = Query(default=None, alias="status"),
    priority: Priority | None = Query(default=None),
    assigned_to: UUID | None = Query(default=None),
    college_id: UUID | None = Query(default=None),
    overdue_sla_only: bool = Query(default=False),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> EnquiryListResponse:
    """List active enquiries with status, priority, assignee, and SLA filters."""
    allowed_ids = await get_scoped_college_ids(db, _user)
    filters = [Enquiry.deleted_at.is_(None)]
    if allowed_ids is not None:
        if allowed_ids:
            filters.append(or_(Enquiry.college_id.in_(allowed_ids), Enquiry.college_id.is_(None)))
        else:
            filters.append(Enquiry.college_id.is_(None))
    if enquiry_status is not None:
        filters.append(Enquiry.status == enquiry_status.value)
    if priority is not None:
        filters.append(Enquiry.priority == priority.value)
    if assigned_to is not None:
        filters.append(Enquiry.assigned_to == assigned_to)
    if college_id is not None:
        filters.append(Enquiry.college_id == college_id)
    if overdue_sla_only:
        filters.append(Enquiry.sla_due_at < datetime.now(UTC))
        filters.append(Enquiry.status.notin_([EnquiryStatus.CONVERTED.value, EnquiryStatus.LOST.value]))

    total = (await db.execute(select(func.count()).select_from(Enquiry).where(*filters))).scalar_one()
    rows = (
        await db.execute(
            select(Enquiry).where(*filters).order_by(Enquiry.created_at.desc()).limit(limit).offset(offset)
        )
    ).scalars().all()

    return EnquiryListResponse(
        items=[EnquiryRead.model_validate(e) for e in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=EnquiryRead, status_code=status.HTTP_201_CREATED)
async def create_enquiry(
    payload: EnquiryCreate,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[User, Depends(require_permission("enquiries:write"))],
) -> Enquiry:
    """Create a new partnership, workshop, or campus hiring enquiry."""
    if payload.college_id is not None:
        await assert_college_in_scope(db, actor, payload.college_id)

    custom_fields = dict(payload.custom_fields)
    custom_fields.setdefault("ball_in_court", payload.ball_in_court)
    custom_fields.setdefault("stage_entered_at", datetime.now(UTC).isoformat())
    custom_fields.setdefault("corporate_wait_days", 0.0)
    custom_fields.setdefault("college_wait_days", 0.0)

    enquiry = Enquiry(
        college_id=payload.college_id,
        contact_id=payload.contact_id,
        source=payload.source.value,
        enquiry_type=payload.enquiry_type.value,
        subject=payload.subject,
        description=payload.description,
        priority=payload.priority.value,
        assigned_to=payload.assigned_to or actor.id,
        sla_due_at=payload.sla_due_at,
        custom_fields=custom_fields,
    )
    db.add(enquiry)
    await db.flush()

    await record_audit_log(
        db,
        actor_id=actor.id,
        entity_type="enquiry",
        entity_id=enquiry.id,
        action=AuditAction.CREATE,
        diff_payload={"after": json_safe_value({"subject": enquiry.subject, "status": enquiry.status})},
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await db.refresh(enquiry)
    return enquiry


@router.get("/{enquiry_id}", response_model=EnquiryRead)
async def get_enquiry(
    enquiry_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
) -> Enquiry:
    """Retrieve a single active enquiry."""
    enquiry = await get_active_or_404(db, Enquiry, enquiry_id, "Enquiry not found")
    if enquiry.college_id is not None:
        await assert_college_in_scope(db, user, enquiry.college_id)
    return enquiry


@router.patch("/{enquiry_id}", response_model=EnquiryRead)
async def update_enquiry(
    enquiry_id: UUID,
    payload: EnquiryUpdate,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[User, Depends(require_permission("enquiries:write"))],
) -> Enquiry:
    """Update enquiry status, assignee, priority, or SLA with optimistic locking."""
    enquiry = await get_active_or_404(db, Enquiry, enquiry_id, "Enquiry not found")
    if enquiry.college_id is not None:
        await assert_college_in_scope(db, actor, enquiry.college_id)

    updates = payload.model_dump(exclude_unset=True, exclude={"version"})
    if updates.get("status") == EnquiryStatus.LOST and not actor.has_permission("enquiries:close"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only partnership managers or admins can mark an enquiry as lost",
        )
    if updates.get("college_id") is not None:
        await assert_college_in_scope(db, actor, updates["college_id"])
    check_and_bump_version(enquiry, payload.version)
    next_bic = updates.pop("ball_in_court", None)
    next_status_obj = updates.get("status")
    next_status = next_status_obj.value if hasattr(next_status_obj, "value") else next_status_obj
    if next_status is not None or next_bic is not None:
        apply_ball_in_court_update(
            enquiry,
            next_status=next_status,
            next_ball_in_court=next_bic,
        )
    before, after = apply_updates_and_diff(enquiry, updates)
    if after:
        action = AuditAction.STATUS_CHANGE if "status" in after else AuditAction.UPDATE
        await record_audit_log(
            db,
            actor_id=actor.id,
            entity_type="enquiry",
            entity_id=enquiry.id,
            action=action,
            diff_payload={"before": before, "after": after},
            ip_address=request.client.host if request.client else None,
        )
    await db.commit()
    await db.refresh(enquiry)
    return enquiry


@router.post("/{enquiry_id}/convert-to-mou", response_model=EnquiryRead)
async def convert_enquiry_to_mou(
    enquiry_id: UUID,
    payload: EnquiryConvertToMoU,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[User, Depends(require_permission("enquiries:convert_mou"))],
) -> Enquiry:
    """Convert an open enquiry into an MoU and link converted_mou_id."""
    enquiry = await get_active_or_404(db, Enquiry, enquiry_id, "Enquiry not found")
    if enquiry.college_id is not None:
        await assert_college_in_scope(db, actor, enquiry.college_id)
    if enquiry.version != payload.version:
        check_and_bump_version(enquiry, payload.version)

    if enquiry.status == EnquiryStatus.CONVERTED.value:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Enquiry is already converted")

    target_college_id = payload.college_id or enquiry.college_id
    if target_college_id is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="college_id is required to convert an enquiry into an MoU",
        )
    await assert_college_in_scope(db, actor, target_college_id)

    dup = await db.execute(select(MoU).where(MoU.mou_number == payload.mou_number))
    if dup.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"MoU number '{payload.mou_number}' already exists",
        )

    check_and_bump_version(enquiry, payload.version)

    mou = MoU(
        college_id=target_college_id,
        mou_number=payload.mou_number,
        title=payload.title or enquiry.subject,
        mou_type=payload.mou_type.value,
        status=MoUStatus.DRAFT.value,
        effective_date=payload.effective_date,
        expiry_date=payload.expiry_date,
        auto_renew=payload.auto_renew,
        terms_metadata=payload.terms_metadata,
        owner_id=actor.id,
    )
    db.add(mou)
    await db.flush()

    for item in payload.deliverables:
        db.add(
            MoUDeliverable(
                mou_id=mou.id,
                title=item.title,
                deliverable_type=item.deliverable_type.value,
                target_count=item.target_count,
                due_date=item.due_date,
            )
        )

    old_status = enquiry.status
    enquiry.college_id = target_college_id
    enquiry.status = EnquiryStatus.CONVERTED.value
    enquiry.converted_mou_id = mou.id

    ip = request.client.host if request.client else None
    await record_audit_log(
        db,
        actor_id=actor.id,
        entity_type="mou",
        entity_id=mou.id,
        action=AuditAction.CREATE,
        diff_payload={"after": json_safe_value({"mou_number": mou.mou_number, "from_enquiry_id": enquiry.id})},
        ip_address=ip,
    )
    await record_audit_log(
        db,
        actor_id=actor.id,
        entity_type="enquiry",
        entity_id=enquiry.id,
        action=AuditAction.STATUS_CHANGE,
        diff_payload={
            "before": {"status": old_status},
            "after": {"status": enquiry.status, "converted_mou_id": str(mou.id)},
        },
        ip_address=ip,
    )
    await db.commit()
    await db.refresh(enquiry)
    return enquiry


@router.post("/{enquiry_id}/convert-to-event", response_model=EnquiryRead)
async def convert_enquiry_to_event(
    enquiry_id: UUID,
    payload: EnquiryConvertToEvent,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[User, Depends(require_permission("enquiries:convert_event"))],
) -> Enquiry:
    """Convert an open enquiry into a planned Event/Workshop and link converted_event_id."""
    enquiry = await get_active_or_404(db, Enquiry, enquiry_id, "Enquiry not found")
    if enquiry.college_id is not None:
        await assert_college_in_scope(db, actor, enquiry.college_id)
    if enquiry.version != payload.version:
        check_and_bump_version(enquiry, payload.version)

    if enquiry.status == EnquiryStatus.CONVERTED.value:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Enquiry is already converted")

    target_college_id = payload.college_id or enquiry.college_id
    if target_college_id is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="college_id is required to convert an enquiry into an Event",
        )
    await assert_college_in_scope(db, actor, target_college_id)

    check_and_bump_version(enquiry, payload.version)

    event = Event(
        college_id=target_college_id,
        title=payload.title or enquiry.subject,
        event_type=payload.event_type.value,
        mode=payload.mode.value,
        venue_or_link=payload.venue_or_link,
        start_at=payload.start_at,
        end_at=payload.end_at,
        capacity=payload.capacity,
        status=EventStatus.PLANNED.value,
        organizer_id=actor.id,
        primary_faculty_id=enquiry.contact_id,
    )
    db.add(event)
    await db.flush()

    old_status = enquiry.status
    enquiry.college_id = target_college_id
    enquiry.status = EnquiryStatus.CONVERTED.value
    enquiry.converted_event_id = event.id

    ip = request.client.host if request.client else None
    await record_audit_log(
        db,
        actor_id=actor.id,
        entity_type="event",
        entity_id=event.id,
        action=AuditAction.CREATE,
        diff_payload={"after": json_safe_value({"title": event.title, "from_enquiry_id": enquiry.id})},
        ip_address=ip,
    )
    await record_audit_log(
        db,
        actor_id=actor.id,
        entity_type="enquiry",
        entity_id=enquiry.id,
        action=AuditAction.STATUS_CHANGE,
        diff_payload={
            "before": {"status": old_status},
            "after": {"status": enquiry.status, "converted_event_id": str(event.id)},
        },
        ip_address=ip,
    )
    await db.commit()
    await db.refresh(enquiry)
    return enquiry


@router.delete("/{enquiry_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_enquiry(
    enquiry_id: UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[User, Depends(require_permission("enquiries:delete"))],
) -> None:
    """Soft-delete an enquiry (admin only)."""
    enquiry = await get_active_or_404(db, Enquiry, enquiry_id, "Enquiry not found")
    if enquiry.college_id is not None:
        await assert_college_in_scope(db, actor, enquiry.college_id)
    enquiry.soft_delete()
    await record_audit_log(
        db,
        actor_id=actor.id,
        entity_type="enquiry",
        entity_id=enquiry.id,
        action=AuditAction.DELETE,
        diff_payload={"before": {"subject": enquiry.subject, "deleted_at": None}},
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
