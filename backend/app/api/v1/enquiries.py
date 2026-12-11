"""Enquiries REST endpoints including one-click conversion to MoU or Event."""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user, require_roles
from app.models.college import College
from app.models.enquiry import Enquiry
from app.models.enums import AuditAction, EnquiryStatus, EventStatus, MoUStatus, Priority, UserRole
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
    filters = [Enquiry.deleted_at.is_(None)]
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
    actor: Annotated[
        User,
        Depends(require_roles(UserRole.ADMIN, UserRole.PARTNERSHIP_MANAGER, UserRole.COORDINATOR)),
    ],
) -> Enquiry:
    """Create a new partnership, workshop, or campus hiring enquiry."""
    if payload.college_id is not None:
        await get_active_or_404(db, College, payload.college_id, "College not found")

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
        custom_fields=payload.custom_fields,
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
    _user: Annotated[User, Depends(get_current_user)],
) -> Enquiry:
    """Retrieve a single active enquiry."""
    return await get_active_or_404(db, Enquiry, enquiry_id, "Enquiry not found")


@router.patch("/{enquiry_id}", response_model=EnquiryRead)
async def update_enquiry(
    enquiry_id: UUID,
    payload: EnquiryUpdate,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[
        User,
        Depends(require_roles(UserRole.ADMIN, UserRole.PARTNERSHIP_MANAGER, UserRole.COORDINATOR)),
    ],
) -> Enquiry:
    """Update enquiry status, assignee, priority, or SLA with optimistic locking."""
    enquiry = await get_active_or_404(db, Enquiry, enquiry_id, "Enquiry not found")
    check_and_bump_version(enquiry, payload.version)

    updates = payload.model_dump(exclude_unset=True, exclude={"version"})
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
    actor: Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.PARTNERSHIP_MANAGER))],
) -> Enquiry:
    """Convert an open enquiry into an MoU and link converted_mou_id."""
    enquiry = await get_active_or_404(db, Enquiry, enquiry_id, "Enquiry not found")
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
    await get_active_or_404(db, College, target_college_id, "College not found")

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
    actor: Annotated[
        User,
        Depends(require_roles(UserRole.ADMIN, UserRole.PARTNERSHIP_MANAGER, UserRole.COORDINATOR)),
    ],
) -> Enquiry:
    """Convert an open enquiry into a planned Event/Workshop and link converted_event_id."""
    enquiry = await get_active_or_404(db, Enquiry, enquiry_id, "Enquiry not found")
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
    await get_active_or_404(db, College, target_college_id, "College not found")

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
