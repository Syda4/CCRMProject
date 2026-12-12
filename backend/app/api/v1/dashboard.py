"""Executive Dashboard KPI aggregation endpoint with Redis short-TTL caching."""

import json
import logging
from datetime import UTC, date, datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.rate_limit import rate_limit
from app.core.redis import create_redis_client
from app.models.college import College
from app.models.enquiry import Enquiry, FollowUpActivity
from app.models.enums import ActivityStatus, EnquiryStatus, EventStatus, MoUStatus
from app.models.event import Event, StudentEngagement
from app.models.mou import MoU
from app.models.user import User

router = APIRouter(prefix="/dashboard", tags=["dashboard"])
logger = logging.getLogger(__name__)

DASHBOARD_CACHE_KEY = "ccrm:dashboard:summary:v1"
DASHBOARD_CACHE_TTL_SECONDS = 30


class CollegeHealthRank(BaseModel):
    id: UUID
    name: str
    code: str
    tier: str
    relationship_score: int


class MoURenewalBucket(BaseModel):
    expiring_7d: int
    expiring_30d: int
    expiring_90d: int
    active_total: int


class DashboardSummaryResponse(BaseModel):
    total_colleges: int
    active_colleges: int
    avg_relationship_score: float
    mou_radar: MoURenewalBucket
    open_enquiries: int
    overdue_sla_enquiries: int
    scheduled_follow_ups: int
    overdue_follow_ups: int
    upcoming_events: int
    total_student_engagements: int
    top_colleges: list[CollegeHealthRank]
    cached: bool = False


async def _read_cache() -> dict[str, Any] | None:
    client = create_redis_client()
    try:
        raw = await client.get(DASHBOARD_CACHE_KEY)
        if raw:
            data = json.loads(raw)
            data["cached"] = True
            return data
    except Exception as exc:
        logger.warning("Dashboard cache read skipped (%s)", type(exc).__name__)
        return None
    finally:
        await client.aclose()
    return None


async def _write_cache(payload: dict[str, Any]) -> None:
    client = create_redis_client()
    try:
        await client.set(DASHBOARD_CACHE_KEY, json.dumps(payload, default=str), ex=DASHBOARD_CACHE_TTL_SECONDS)
    except Exception as exc:
        logger.warning("Dashboard cache write skipped (%s)", type(exc).__name__)
        return None
    finally:
        await client.aclose()


@router.get(
    "/summary",
    response_model=DashboardSummaryResponse,
    dependencies=[Depends(rate_limit(max_requests=120, window_seconds=60))],
)
async def get_dashboard_summary(
    db: Annotated[AsyncSession, Depends(get_db)],
    _user: Annotated[User, Depends(get_current_user)],
) -> DashboardSummaryResponse:
    """Return executive CRM KPIs, MoU renewal radar, and health leaderboard."""
    cached = await _read_cache()
    if cached is not None:
        return DashboardSummaryResponse(**cached)

    now = datetime.now(UTC)
    today = date.today()

    colleges = (
        await db.execute(select(College).where(College.deleted_at.is_(None)))
    ).scalars().all()
    active_colleges = [c for c in colleges if c.status == "active"]
    avg_score = round(sum(c.relationship_score for c in colleges) / len(colleges), 1) if colleges else 0.0
    top_colleges = sorted(colleges, key=lambda c: c.relationship_score, reverse=True)[:5]

    mous = (
        await db.execute(
            select(MoU).where(
                MoU.deleted_at.is_(None),
                MoU.status.in_([MoUStatus.ACTIVE.value, MoUStatus.EXPIRING_SOON.value]),
            )
        )
    ).scalars().all()
    exp_7 = sum(1 for m in mous if (m.expiry_date - today).days <= 7)
    exp_30 = sum(1 for m in mous if (m.expiry_date - today).days <= 30)
    exp_90 = sum(1 for m in mous if (m.expiry_date - today).days <= 90)

    enquiries = (
        await db.execute(
            select(Enquiry).where(
                Enquiry.deleted_at.is_(None),
                Enquiry.status.notin_([EnquiryStatus.CONVERTED.value, EnquiryStatus.LOST.value]),
            )
        )
    ).scalars().all()
    overdue_sla = sum(1 for e in enquiries if e.sla_due_at is not None and e.sla_due_at < now)

    activities = (
        await db.execute(select(FollowUpActivity).where(FollowUpActivity.deleted_at.is_(None)))
    ).scalars().all()
    scheduled_fu = sum(1 for a in activities if a.status == ActivityStatus.SCHEDULED.value)
    overdue_fu = sum(1 for a in activities if a.status == ActivityStatus.OVERDUE.value)

    events = (
        await db.execute(
            select(Event).where(
                Event.deleted_at.is_(None),
                Event.status != EventStatus.CANCELLED.value,
            )
        )
    ).scalars().all()
    upcoming_events = sum(1 for e in events if e.start_at >= now)

    total_student_engagements = (
        await db.execute(select(func.count()).select_from(StudentEngagement))
    ).scalar_one()

    summary = DashboardSummaryResponse(
        total_colleges=len(colleges),
        active_colleges=len(active_colleges),
        avg_relationship_score=avg_score,
        mou_radar=MoURenewalBucket(
            expiring_7d=exp_7,
            expiring_30d=exp_30,
            expiring_90d=exp_90,
            active_total=len(mous),
        ),
        open_enquiries=len(enquiries),
        overdue_sla_enquiries=overdue_sla,
        scheduled_follow_ups=scheduled_fu,
        overdue_follow_ups=overdue_fu,
        upcoming_events=upcoming_events,
        total_student_engagements=total_student_engagements,
        top_colleges=[
            CollegeHealthRank(
                id=c.id,
                name=c.name,
                code=c.code,
                tier=c.tier,
                relationship_score=c.relationship_score,
            )
            for c in top_colleges
        ],
        cached=False,
    )
    await _write_cache(summary.model_dump(mode="json"))
    return summary
