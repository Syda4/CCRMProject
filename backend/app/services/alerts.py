"""Idempotent MoU expiry, enquiry SLA breach, and follow-up reminder alert services."""

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enquiry import Enquiry, FollowUpActivity
from app.models.enums import ActivityStatus, EnquiryStatus, MoUStatus, NotificationCategory
from app.models.mou import MoU, MoUAlertLog
from app.models.operations import Notification

DEFAULT_MOU_THRESHOLDS = (90, 60, 30, 7, 0)


async def check_mou_expiries(
    db: AsyncSession,
    celery_task_id: str,
    *,
    today: date | None = None,
    thresholds: tuple[int, ...] = DEFAULT_MOU_THRESHOLDS,
) -> int:
    """Scan active/expiring MoUs and dispatch idempotent threshold notifications."""
    ref_today = today or date.today()
    mous = (
        await db.execute(
            select(MoU).where(
                MoU.deleted_at.is_(None),
                MoU.status.in_([MoUStatus.ACTIVE.value, MoUStatus.EXPIRING_SOON.value]),
            )
        )
    ).scalars().all()

    alerts_created = 0
    sorted_thresholds = sorted(thresholds)

    for mou in mous:
        days_left = (mou.expiry_date - ref_today).days
        if days_left < 0:
            mou.status = MoUStatus.EXPIRED.value
        elif days_left <= 30 and mou.status == MoUStatus.ACTIVE.value:
            mou.status = MoUStatus.EXPIRING_SOON.value

        matched_threshold: int | None = None
        for t in sorted_thresholds:
            if days_left <= t:
                matched_threshold = t
                break
        if matched_threshold is None:
            continue

        already_sent = (
            await db.execute(
                select(MoUAlertLog).where(
                    MoUAlertLog.mou_id == mou.id,
                    MoUAlertLog.alert_threshold_days == matched_threshold,
                )
            )
        ).scalar_one_or_none()
        if already_sent is not None:
            continue

        db.add(
            MoUAlertLog(
                mou_id=mou.id,
                alert_threshold_days=matched_threshold,
                recipients=[str(mou.owner_id)],
                celery_task_id=celery_task_id,
            )
        )
        db.add(
            Notification(
                user_id=mou.owner_id,
                category=NotificationCategory.MOU_EXPIRY.value,
                title=f"MoU {mou.mou_number} Expiry Alert ({matched_threshold}d)",
                message=f"MoU '{mou.title}' expires on {mou.expiry_date.isoformat()} ({days_left} days remaining).",
                entity_ref={"type": "mou", "id": str(mou.id), "threshold": matched_threshold},
            )
        )
        alerts_created += 1

    await db.commit()
    return alerts_created


async def check_enquiry_slas(db: AsyncSession, *, now: datetime | None = None) -> int:
    """Create notifications for open enquiries past their SLA due timestamp."""
    ref_now = now or datetime.now(UTC)
    open_enquiries = (
        await db.execute(
            select(Enquiry).where(
                Enquiry.deleted_at.is_(None),
                Enquiry.status.notin_([EnquiryStatus.CONVERTED.value, EnquiryStatus.LOST.value]),
                Enquiry.sla_due_at.is_not(None),
                Enquiry.sla_due_at < ref_now,
                Enquiry.assigned_to.is_not(None),
            )
        )
    ).scalars().all()

    existing_notifs = (
        await db.execute(
            select(Notification).where(
                Notification.category == NotificationCategory.ENQUIRY_SLA.value,
                Notification.is_read.is_(False),
            )
        )
    ).scalars().all()
    notified_ids = {n.entity_ref.get("id") for n in existing_notifs if isinstance(n.entity_ref, dict)}

    created = 0
    for enquiry in open_enquiries:
        if str(enquiry.id) in notified_ids or enquiry.assigned_to is None:
            continue
        db.add(
            Notification(
                user_id=enquiry.assigned_to,
                category=NotificationCategory.ENQUIRY_SLA.value,
                title=f"Enquiry SLA Breached: {enquiry.subject}",
                message=f"Enquiry '{enquiry.subject}' passed its SLA deadline ({enquiry.sla_due_at}).",
                entity_ref={"type": "enquiry", "id": str(enquiry.id)},
            )
        )
        created += 1

    await db.commit()
    return created


async def send_follow_up_reminders(
    db: AsyncSession,
    *,
    now: datetime | None = None,
    horizon_hours: int = 24,
) -> int:
    """Remind owners of due/upcoming follow-up activities and flag overdue items."""
    ref_now = now or datetime.now(UTC)
    cutoff = ref_now + timedelta(hours=horizon_hours)
    activities = (
        await db.execute(
            select(FollowUpActivity).where(
                FollowUpActivity.deleted_at.is_(None),
                FollowUpActivity.status == ActivityStatus.SCHEDULED.value,
                FollowUpActivity.next_follow_up_at.is_not(None),
                FollowUpActivity.next_follow_up_at <= cutoff,
            )
        )
    ).scalars().all()

    existing_notifs = (
        await db.execute(
            select(Notification).where(
                Notification.category == NotificationCategory.FOLLOW_UP_DUE.value,
                Notification.is_read.is_(False),
            )
        )
    ).scalars().all()
    notified_ids = {n.entity_ref.get("id") for n in existing_notifs if isinstance(n.entity_ref, dict)}

    created = 0
    for activity in activities:
        if activity.next_follow_up_at and activity.next_follow_up_at < ref_now:
            activity.status = ActivityStatus.OVERDUE.value
        if str(activity.id) in notified_ids:
            continue
        db.add(
            Notification(
                user_id=activity.owner_id,
                category=NotificationCategory.FOLLOW_UP_DUE.value,
                title=f"Follow-up Due: {activity.subject}",
                message=f"Scheduled follow-up '{activity.subject}' is due at {activity.next_follow_up_at}.",
                entity_ref={"type": "follow_up_activity", "id": str(activity.id)},
            )
        )
        created += 1

    await db.commit()
    return created
