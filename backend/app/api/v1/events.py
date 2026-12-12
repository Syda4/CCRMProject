"""Events and Event Sessions REST endpoints with MoU deliverable auto-crediting."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user, require_roles
from app.models.college import College
from app.models.enums import AuditAction, EventMode, EventStatus, EventType, UserRole
from app.models.event import Event, EventSession
from app.models.mou import MoU, MoUDeliverable
from app.models.user import User
from app.schemas.event import (
    EventCreate,
    EventDetailRead,
    EventListResponse,
    EventRead,
    EventSessionCreate,
    EventSessionRead,
    EventUpdate,
)
from app.services.audit import record_audit_log
from app.services.crud_helpers import apply_updates_and_diff, get_active_or_404, json_safe_value
from app.services.mou import sync_deliverable_status

router = APIRouter(prefix="/events", tags=["events"])


@router.get("", response_model=EventListResponse)
async def list_events(
    db: Annotated[AsyncSession, Depends(get_db)],
    _user: Annotated[User, Depends(get_current_user)],
    college_id: UUID | None = Query(default=None),
    mou_id: UUID | None = Query(default=None),
    event_type: EventType | None = Query(default=None),
    mode: EventMode | None = Query(default=None),
    event_status: EventStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> EventListResponse:
    """List active events and workshops with filtering and pagination."""
    filters = [Event.deleted_at.is_(None)]
    if college_id is not None:
        filters.append(Event.college_id == college_id)
    if mou_id is not None:
        filters.append(Event.mou_id == mou_id)
    if event_type is not None:
        filters.append(Event.event_type == event_type.value)
    if mode is not None:
        filters.append(Event.mode == mode.value)
    if event_status is not None:
        filters.append(Event.status == event_status.value)

    total = (await db.execute(select(func.count()).select_from(Event).where(*filters))).scalar_one()
    rows = (
        await db.execute(select(Event).where(*filters).order_by(Event.start_at.desc()).limit(limit).offset(offset))
    ).scalars().all()

    return EventListResponse(
        items=[EventRead.model_validate(e) for e in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=EventDetailRead, status_code=status.HTTP_201_CREATED)
async def create_event(
    payload: EventCreate,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[
        User,
        Depends(require_roles(UserRole.ADMIN, UserRole.PARTNERSHIP_MANAGER, UserRole.COORDINATOR)),
    ],
) -> EventDetailRead:
    """Create an Event/Workshop with optional multi-track sessions and dynamic registration schema."""
    await get_active_or_404(db, College, payload.college_id, "College not found")
    if payload.mou_id is not None:
        mou = await get_active_or_404(db, MoU, payload.mou_id, "MoU not found")
        if mou.college_id != payload.college_id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="mou_id does not belong to the specified college",
            )
    if payload.deliverable_id is not None:
        deliv = await get_active_or_404(db, MoUDeliverable, payload.deliverable_id, "MoU deliverable not found")
        if payload.mou_id is not None and deliv.mou_id != payload.mou_id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="deliverable_id does not belong to the specified MoU",
            )

    event = Event(
        college_id=payload.college_id,
        mou_id=payload.mou_id,
        deliverable_id=payload.deliverable_id,
        title=payload.title,
        event_type=payload.event_type.value,
        mode=payload.mode.value,
        venue_or_link=payload.venue_or_link,
        start_at=payload.start_at,
        end_at=payload.end_at,
        capacity=payload.capacity,
        status=payload.status.value,
        organizer_id=payload.organizer_id or actor.id,
        primary_faculty_id=payload.primary_faculty_id,
        form_schema=payload.form_schema,
    )
    db.add(event)
    await db.flush()

    created_sessions: list[EventSession] = []
    for item in payload.sessions:
        sess = EventSession(
            event_id=event.id,
            title=item.title,
            speaker_name=item.speaker_name,
            speaker_affiliation=item.speaker_affiliation,
            track_name=item.track_name,
            session_start=item.session_start,
            session_end=item.session_end,
            metadata_=item.metadata,
        )
        db.add(sess)
        created_sessions.append(sess)
    await db.flush()

    await record_audit_log(
        db,
        actor_id=actor.id,
        entity_type="event",
        entity_id=event.id,
        action=AuditAction.CREATE,
        diff_payload={
            "after": json_safe_value(
                {"title": event.title, "college_id": event.college_id, "session_count": len(created_sessions)}
            )
        },
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await db.refresh(event)

    detail = EventDetailRead.model_validate(event)
    detail.sessions = [EventSessionRead.model_validate(s) for s in created_sessions]
    return detail


@router.get("/{event_id}", response_model=EventDetailRead)
async def get_event(
    event_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    _user: Annotated[User, Depends(get_current_user)],
) -> EventDetailRead:
    """Retrieve a single active Event along with its scheduled sessions."""
    event = await get_active_or_404(db, Event, event_id, "Event not found")
    sessions = (
        await db.execute(
            select(EventSession).where(EventSession.event_id == event_id).order_by(EventSession.session_start)
        )
    ).scalars().all()
    detail = EventDetailRead.model_validate(event)
    detail.sessions = [EventSessionRead.model_validate(s) for s in sessions]
    return detail


@router.patch("/{event_id}", response_model=EventRead)
async def update_event(
    event_id: UUID,
    payload: EventUpdate,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[
        User,
        Depends(require_roles(UserRole.ADMIN, UserRole.PARTNERSHIP_MANAGER, UserRole.COORDINATOR)),
    ],
) -> Event:
    """Update an Event; auto-credits linked MoU deliverable when marked completed."""
    event = await get_active_or_404(db, Event, event_id, "Event not found")
    updates = payload.model_dump(exclude_unset=True)

    new_start = updates.get("start_at", event.start_at)
    new_end = updates.get("end_at", event.end_at)
    if new_end <= new_start:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="end_at must be after start_at",
        )

    previous_status = event.status
    before, after = apply_updates_and_diff(event, updates)
    ip = request.client.host if request.client else None

    if (
        previous_status != EventStatus.COMPLETED.value
        and event.status == EventStatus.COMPLETED.value
        and event.deliverable_id is not None
    ):
        deliverable = (
            await db.execute(select(MoUDeliverable).where(MoUDeliverable.id == event.deliverable_id))
        ).scalar_one_or_none()
        if deliverable is not None:
            old_count = deliverable.completed_count
            old_deliv_status = deliverable.status
            deliverable.completed_count += 1
            sync_deliverable_status(deliverable)
            await record_audit_log(
                db,
                actor_id=actor.id,
                entity_type="mou_deliverable",
                entity_id=deliverable.id,
                action=AuditAction.UPDATE,
                diff_payload={
                    "before": {"completed_count": old_count, "status": old_deliv_status},
                    "after": {
                        "completed_count": deliverable.completed_count,
                        "status": deliverable.status,
                        "credited_by_event": str(event.id),
                    },
                },
                ip_address=ip,
            )

    if after:
        action = AuditAction.STATUS_CHANGE if "status" in after else AuditAction.UPDATE
        await record_audit_log(
            db,
            actor_id=actor.id,
            entity_type="event",
            entity_id=event.id,
            action=action,
            diff_payload={"before": before, "after": after},
            ip_address=ip,
        )

    await db.commit()
    await db.refresh(event)
    return event


@router.post("/{event_id}/sessions", response_model=EventSessionRead, status_code=status.HTTP_201_CREATED)
async def add_event_session(
    event_id: UUID,
    payload: EventSessionCreate,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[
        User,
        Depends(require_roles(UserRole.ADMIN, UserRole.PARTNERSHIP_MANAGER, UserRole.COORDINATOR)),
    ],
) -> EventSession:
    """Schedule a speaker/track session under an existing active Event."""
    await get_active_or_404(db, Event, event_id, "Event not found")
    session_obj = EventSession(
        event_id=event_id,
        title=payload.title,
        speaker_name=payload.speaker_name,
        speaker_affiliation=payload.speaker_affiliation,
        track_name=payload.track_name,
        session_start=payload.session_start,
        session_end=payload.session_end,
        metadata_=payload.metadata,
    )
    db.add(session_obj)
    await db.flush()

    await record_audit_log(
        db,
        actor_id=actor.id,
        entity_type="event_session",
        entity_id=session_obj.id,
        action=AuditAction.CREATE,
        diff_payload={"after": {"event_id": str(event_id), "title": session_obj.title}},
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await db.refresh(session_obj)
    return session_obj


@router.delete("/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_event(
    event_id: UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.PARTNERSHIP_MANAGER))],
) -> None:
    """Soft-delete an Event."""
    event = await get_active_or_404(db, Event, event_id, "Event not found")
    event.soft_delete()
    await record_audit_log(
        db,
        actor_id=actor.id,
        entity_type="event",
        entity_id=event.id,
        action=AuditAction.DELETE,
        diff_payload={"before": {"title": event.title, "deleted_at": None}},
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
