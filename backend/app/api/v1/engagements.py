"""Student event registrations, attendance, feedback aggregation, and certificate issuance."""

import secrets
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user, require_permission
from app.core.scope import assert_college_in_scope
from app.models.college import College
from app.models.enums import AuditAction, EventStatus, RegistrationStatus
from app.models.event import Event, Student, StudentEngagement
from app.models.user import User
from app.schemas.event import (
    CertificateVerifyResponse,
    EngagementAttendanceRequest,
    EngagementFeedbackRequest,
    EngagementRead,
    EngagementRegisterRequest,
)
from app.services.audit import record_audit_log
from app.services.crud_helpers import get_active_or_404

router = APIRouter(tags=["engagements"])


def _validate_submission_answers(form_schema: list[dict], answers: dict) -> None:
    """Ensure every required dynamic field in event.form_schema is provided."""
    for field in form_schema:
        if not isinstance(field, dict):
            continue
        name = field.get("name")
        if field.get("required") and name:
            val = answers.get(name)
            if val is None or (isinstance(val, str) and not val.strip()):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=f"Missing required registration field: '{name}'",
                )


async def _recompute_feedback_summary(db: AsyncSession, event: Event) -> None:
    """Recalculate materialized avg_rating, NPS, and response count on Event."""
    ratings = (
        await db.execute(
            select(StudentEngagement).where(
                StudentEngagement.event_id == event.id,
                StudentEngagement.feedback_rating.is_not(None),
            )
        )
    ).scalars().all()
    values = [int(r.feedback_rating) for r in ratings if r.feedback_rating is not None]
    if not values:
        event.feedback_summary = {}
        return
    total = len(values)
    avg_rating = round(sum(values) / total, 2)
    promoters = sum(1 for v in values if v == 5)
    detractors = sum(1 for v in values if v <= 3)
    nps = round(((promoters - detractors) / total) * 100)
    event.feedback_summary = {"avg_rating": avg_rating, "nps": nps, "responses": total}


@router.get("/events/{event_id}/engagements", response_model=list[EngagementRead])
async def list_event_engagements(
    event_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
) -> list[StudentEngagement]:
    """List student registrations and engagement metrics for an Event."""
    event = await get_active_or_404(db, Event, event_id, "Event not found")
    await assert_college_in_scope(db, user, event.college_id)
    rows = (
        await db.execute(select(StudentEngagement).where(StudentEngagement.event_id == event_id))
    ).scalars().all()
    return list(rows)


@router.post(
    "/events/{event_id}/registrations",
    response_model=EngagementRead,
    status_code=status.HTTP_201_CREATED,
)
async def register_student_for_event(
    event_id: UUID,
    payload: EngagementRegisterRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[User, Depends(require_permission("engagements:write"))],
) -> StudentEngagement:
    """Register a student for an event, auto-waitlisting when capacity is full."""
    event = await get_active_or_404(db, Event, event_id, "Event not found")
    await assert_college_in_scope(db, actor, event.college_id)
    if event.status in (EventStatus.COMPLETED.value, EventStatus.CANCELLED.value):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Registrations closed for event in '{event.status}' status",
        )

    student = await get_active_or_404(db, Student, payload.student_id, "Student not found")
    if student.college_id != event.college_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Student does not belong to the hosting college for this event",
        )
    _validate_submission_answers(event.form_schema, payload.submission_answers)

    dup = await db.execute(
        select(StudentEngagement).where(
            StudentEngagement.student_id == payload.student_id,
            StudentEngagement.event_id == event_id,
        )
    )
    if dup.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Student is already registered for this event",
        )

    reg_status = RegistrationStatus.REGISTERED.value
    if event.capacity is not None:
        active_count = (
            await db.execute(
                select(func.count())
                .select_from(StudentEngagement)
                .where(
                    StudentEngagement.event_id == event_id,
                    StudentEngagement.registration_status.in_(
                        [
                            RegistrationStatus.REGISTERED.value,
                            RegistrationStatus.ATTENDED.value,
                            RegistrationStatus.CERTIFIED.value,
                        ]
                    ),
                )
            )
        ).scalar_one()
        if active_count >= event.capacity:
            reg_status = RegistrationStatus.WAITLISTED.value

    engagement = StudentEngagement(
        student_id=payload.student_id,
        event_id=event_id,
        registration_status=reg_status,
        submission_answers=payload.submission_answers,
    )
    db.add(engagement)
    await db.flush()

    await record_audit_log(
        db,
        actor_id=actor.id,
        entity_type="student_engagement",
        entity_id=engagement.id,
        action=AuditAction.CREATE,
        diff_payload={"after": {"event_id": str(event_id), "student_id": str(payload.student_id), "status": reg_status}},
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await db.refresh(engagement)
    return engagement


@router.patch("/engagements/{engagement_id}/attendance", response_model=EngagementRead)
async def mark_attendance_and_score(
    engagement_id: UUID,
    payload: EngagementAttendanceRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[User, Depends(require_permission("engagements:write"))],
) -> StudentEngagement:
    """Mark attendance and optional assessment score for a student engagement."""
    engagement = (
        await db.execute(select(StudentEngagement).where(StudentEngagement.id == engagement_id))
    ).scalar_one_or_none()
    if engagement is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Engagement not found")
    event = await get_active_or_404(db, Event, engagement.event_id, "Event not found")
    await assert_college_in_scope(db, actor, event.college_id)

    old_status = engagement.registration_status
    engagement.registration_status = payload.registration_status.value
    if payload.registration_status in (RegistrationStatus.ATTENDED, RegistrationStatus.CERTIFIED):
        engagement.attendance_marked_at = datetime.now(UTC)
    if payload.assessment_score is not None:
        engagement.assessment_score = payload.assessment_score

    await record_audit_log(
        db,
        actor_id=actor.id,
        entity_type="student_engagement",
        entity_id=engagement.id,
        action=AuditAction.STATUS_CHANGE,
        diff_payload={"before": {"registration_status": old_status}, "after": {"registration_status": engagement.registration_status}},
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await db.refresh(engagement)
    return engagement


@router.post("/engagements/{engagement_id}/feedback", response_model=EngagementRead)
async def submit_engagement_feedback(
    engagement_id: UUID,
    payload: EngagementFeedbackRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[User, Depends(require_permission("engagements:feedback"))],
) -> StudentEngagement:
    """Record student feedback (1-5) and recalculate Event.feedback_summary."""
    engagement = (
        await db.execute(select(StudentEngagement).where(StudentEngagement.id == engagement_id))
    ).scalar_one_or_none()
    if engagement is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Engagement not found")

    event = await get_active_or_404(db, Event, engagement.event_id, "Event not found")
    await assert_college_in_scope(db, actor, event.college_id)

    engagement.feedback_rating = payload.feedback_rating
    engagement.feedback_comment = payload.feedback_comment
    await db.flush()

    await _recompute_feedback_summary(db, event)

    await db.commit()
    await db.refresh(engagement)
    return engagement


@router.post("/engagements/{engagement_id}/certificate", response_model=EngagementRead)
async def issue_certificate(
    engagement_id: UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[User, Depends(require_permission("engagements:certificate"))],
) -> StudentEngagement:
    """Idempotently issue a unique verifiable certificate_code for an attended engagement."""
    engagement = (
        await db.execute(select(StudentEngagement).where(StudentEngagement.id == engagement_id))
    ).scalar_one_or_none()
    if engagement is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Engagement not found")
    event = await get_active_or_404(db, Event, engagement.event_id, "Event not found")
    await assert_college_in_scope(db, actor, event.college_id)

    if engagement.registration_status not in (
        RegistrationStatus.ATTENDED.value,
        RegistrationStatus.CERTIFIED.value,
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Certificate can only be issued after attendance is marked",
        )

    if not engagement.certificate_code:
        engagement.certificate_code = f"CCRM-{secrets.token_hex(6).upper()}"
        engagement.registration_status = RegistrationStatus.CERTIFIED.value
        await record_audit_log(
            db,
            actor_id=actor.id,
            entity_type="student_engagement",
            entity_id=engagement.id,
            action=AuditAction.STATUS_CHANGE,
            diff_payload={"after": {"certificate_code": engagement.certificate_code}},
            ip_address=request.client.host if request.client else None,
        )
        await db.commit()
        await db.refresh(engagement)
    return engagement


@router.get("/certificates/{certificate_code}", response_model=CertificateVerifyResponse)
async def verify_certificate(
    certificate_code: str,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CertificateVerifyResponse:
    """Public verification endpoint for issued CCRM student certificates."""
    engagement = (
        await db.execute(
            select(StudentEngagement).where(StudentEngagement.certificate_code == certificate_code)
        )
    ).scalar_one_or_none()
    if engagement is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Certificate not found")

    student = (await db.execute(select(Student).where(Student.id == engagement.student_id))).scalar_one()
    event = (await db.execute(select(Event).where(Event.id == engagement.event_id))).scalar_one()
    college = (await db.execute(select(College).where(College.id == student.college_id))).scalar_one()

    return CertificateVerifyResponse(
        certificate_code=certificate_code,
        student_name=student.full_name,
        college_name=college.name,
        event_title=event.title,
        event_date=event.start_at,
        registration_status=engagement.registration_status,
    )
