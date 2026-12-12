"""Nightly Relationship Health Score (0-100) computation service."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.college import College
from app.models.enquiry import FollowUpActivity
from app.models.enums import ActivityStatus, CollegeStatus, EventStatus, MoUStatus
from app.models.event import Event
from app.models.mou import MoU, MoUDeliverable


async def compute_college_health_score(
    db: AsyncSession,
    college: College,
    *,
    now: datetime | None = None,
) -> int:
    """Compute weighted health score (0-100) from MoUs, follow-ups, events, and feedback."""
    ref_now = now or datetime.now(UTC)

    # 1. MoU deliverable fulfillment (max 40 pts)
    mous = (
        await db.execute(
            select(MoU).where(
                MoU.college_id == college.id,
                MoU.deleted_at.is_(None),
                MoU.status.in_([MoUStatus.ACTIVE.value, MoUStatus.EXPIRING_SOON.value]),
            )
        )
    ).scalars().all()

    mou_score = 0.0
    if mous:
        mou_ids = [m.id for m in mous]
        deliverables = (
            await db.execute(select(MoUDeliverable).where(MoUDeliverable.mou_id.in_(mou_ids)))
        ).scalars().all()
        if deliverables:
            ratios = [min(1.0, d.completed_count / d.target_count) for d in deliverables if d.target_count > 0]
            mou_score = (sum(ratios) / len(ratios)) * 40.0 if ratios else 15.0
        else:
            mou_score = 15.0

    # 2. Follow-up recency (max 25 pts)
    completed_activities = (
        await db.execute(
            select(FollowUpActivity).where(
                FollowUpActivity.college_id == college.id,
                FollowUpActivity.deleted_at.is_(None),
                FollowUpActivity.status == ActivityStatus.COMPLETED.value,
                FollowUpActivity.completed_at.is_not(None),
            )
        )
    ).scalars().all()
    followup_score = 0
    if completed_activities:
        latest = max(a.completed_at for a in completed_activities if a.completed_at is not None)
        age_days = (ref_now - latest).days
        if age_days <= 14:
            followup_score = 25
        elif age_days <= 30:
            followup_score = 20
        elif age_days <= 60:
            followup_score = 12
        elif age_days <= 90:
            followup_score = 6

    # 3. Event cadence in last 180 days (max 20 pts) & 4. Student feedback (max 15 pts)
    cutoff_180d = ref_now - timedelta(days=180)
    events = (
        await db.execute(
            select(Event).where(
                Event.college_id == college.id,
                Event.deleted_at.is_(None),
                Event.status != EventStatus.CANCELLED.value,
            )
        )
    ).scalars().all()
    recent_events = [e for e in events if e.start_at >= cutoff_180d]
    if len(recent_events) >= 3:
        event_score = 20
    elif len(recent_events) == 2:
        event_score = 15
    elif len(recent_events) == 1:
        event_score = 10
    else:
        event_score = 0

    rated = [
        float(e.feedback_summary["avg_rating"])
        for e in events
        if isinstance(e.feedback_summary, dict) and e.feedback_summary.get("avg_rating") is not None
    ]
    feedback_score = (sum(rated) / len(rated) / 5.0) * 15.0 if rated else 7.0

    total = max(0, min(100, round(mou_score + followup_score + event_score + feedback_score)))
    college.relationship_score = total
    return total


async def refresh_all_college_scores(db: AsyncSession, *, now: datetime | None = None) -> int:
    """Recalculate health scores for all active/onboarding partner colleges."""
    colleges = (
        await db.execute(
            select(College).where(
                College.deleted_at.is_(None),
                College.status.in_([CollegeStatus.ACTIVE.value, CollegeStatus.ONBOARDING.value]),
            )
        )
    ).scalars().all()
    for college in colleges:
        await compute_college_health_score(db, college, now=now)
    await db.commit()
    return len(colleges)
