"""Executive Dashboard KPI aggregation endpoint with Redis short-TTL caching."""

import json
import logging
from datetime import UTC, date, datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user, require_permission
from app.core.rate_limit import rate_limit
from app.core.redis import create_redis_client
from app.core.scope import get_scoped_college_ids, scope_cache_key
from app.models.college import College
from app.models.enquiry import Enquiry, FollowUpActivity
from app.models.enums import ActivityStatus, EnquiryStatus, EventStatus, MoUStatus
from app.models.event import Event, Student, StudentEngagement
from app.models.mou import MoU, MoUDeliverable
from app.models.user import User
from app.services.scoring import refresh_all_college_scores
from app.services.signals import compute_academic_pulse, compute_mou_muq, compute_skill_resonance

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


class FlaggedMoUItem(BaseModel):
    id: UUID
    mou_number: str
    title: str
    status: str
    muq_classification: str
    muq_score: int
    expiry_date: date


class FlaggedCollegeItem(BaseModel):
    id: UUID
    name: str
    code: str
    pulse_status: str
    days_remaining: int


class RecomputeSignalsResponse(BaseModel):
    colleges_updated: int
    mous_evaluated: int
    overdue_follow_ups: int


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
    portfolio_avg_muq: int = 0
    zombie_mous: int = 0
    cooling_or_dormant_colleges: int = 0
    skill_resonance_pct: int = 0
    top_untapped_skills: list[str] = Field(default_factory=list)
    flagged_mous: list[FlaggedMoUItem] = Field(default_factory=list)
    flagged_colleges: list[FlaggedCollegeItem] = Field(default_factory=list)
    pulse_distribution: dict[str, int] = Field(default_factory=dict)
    enquiry_stage_counts: dict[str, int] = Field(default_factory=dict)
    cached: bool = False


async def _read_cache(cache_key: str) -> dict[str, Any] | None:
    client = create_redis_client()
    try:
        raw = await client.get(cache_key)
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


async def _write_cache(cache_key: str, payload: dict[str, Any]) -> None:
    client = create_redis_client()
    try:
        await client.set(cache_key, json.dumps(payload, default=str), ex=DASHBOARD_CACHE_TTL_SECONDS)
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
    user: Annotated[User, Depends(get_current_user)],
) -> DashboardSummaryResponse:
    """Return executive CRM KPIs, MoU renewal radar, and health leaderboard."""
    cache_key = f"{DASHBOARD_CACHE_KEY}:{scope_cache_key(user)}"
    cached = await _read_cache(cache_key)
    if cached is not None:
        return DashboardSummaryResponse(**cached)

    now = datetime.now(UTC)
    today = date.today()
    allowed_ids = await get_scoped_college_ids(db, user)

    college_filters = [College.deleted_at.is_(None)]
    if allowed_ids is not None:
        college_filters.append(College.id.in_(allowed_ids))
    colleges = (
        await db.execute(select(College).where(*college_filters))
    ).scalars().all() if (allowed_ids is None or allowed_ids) else []
    active_colleges = [c for c in colleges if c.status == "active"]
    avg_score = round(sum(c.relationship_score for c in colleges) / len(colleges), 1) if colleges else 0.0
    top_colleges = sorted(colleges, key=lambda c: c.relationship_score, reverse=True)[:5]

    mou_filters = [
        MoU.deleted_at.is_(None),
        MoU.status.in_([MoUStatus.ACTIVE.value, MoUStatus.EXPIRING_SOON.value]),
    ]
    if allowed_ids is not None:
        mou_filters.append(MoU.college_id.in_(allowed_ids))
    mous = (
        await db.execute(select(MoU).where(*mou_filters))
    ).scalars().all() if (allowed_ids is None or allowed_ids) else []
    exp_7 = sum(1 for m in mous if (m.expiry_date - today).days <= 7)
    exp_30 = sum(1 for m in mous if (m.expiry_date - today).days <= 30)
    exp_90 = sum(1 for m in mous if (m.expiry_date - today).days <= 90)

    enquiry_filters = [
        Enquiry.deleted_at.is_(None),
        Enquiry.status.notin_([EnquiryStatus.CONVERTED.value, EnquiryStatus.LOST.value]),
    ]
    if allowed_ids is not None:
        if allowed_ids:
            enquiry_filters.append(or_(Enquiry.college_id.in_(allowed_ids), Enquiry.college_id.is_(None)))
        else:
            enquiry_filters.append(Enquiry.college_id.is_(None))
    enquiries = (await db.execute(select(Enquiry).where(*enquiry_filters))).scalars().all()
    overdue_sla = sum(1 for e in enquiries if e.sla_due_at is not None and e.sla_due_at < now)

    activity_filters = [FollowUpActivity.deleted_at.is_(None)]
    if allowed_ids is not None:
        activity_filters.append(FollowUpActivity.college_id.in_(allowed_ids))
    activities = (
        await db.execute(select(FollowUpActivity).where(*activity_filters))
    ).scalars().all() if (allowed_ids is None or allowed_ids) else []
    scheduled_fu = sum(1 for a in activities if a.status == ActivityStatus.SCHEDULED.value)
    overdue_fu = sum(1 for a in activities if a.status == ActivityStatus.OVERDUE.value)

    event_filters = [
        Event.deleted_at.is_(None),
        Event.status != EventStatus.CANCELLED.value,
    ]
    if allowed_ids is not None:
        event_filters.append(Event.college_id.in_(allowed_ids))
    events = (
        await db.execute(select(Event).where(*event_filters))
    ).scalars().all() if (allowed_ids is None or allowed_ids) else []
    upcoming_events = sum(1 for e in events if e.start_at >= now)

    if allowed_ids is None:
        total_student_engagements = (
            await db.execute(select(func.count()).select_from(StudentEngagement))
        ).scalar_one()
    elif events:
        scoped_event_ids = [e.id for e in events]
        total_student_engagements = (
            await db.execute(
                select(func.count())
                .select_from(StudentEngagement)
                .where(StudentEngagement.event_id.in_(scoped_event_ids))
            )
        ).scalar_one()
    else:
        total_student_engagements = 0

    pulse_dist = {"active": 0, "cooling": 0, "dormant": 0, "blackout_paused": 0}
    flagged_colleges: list[FlaggedCollegeItem] = []
    for c in colleges:
        p = compute_academic_pulse(c, now=now)
        p_status = str(p["status"])
        pulse_dist[p_status] = pulse_dist.get(p_status, 0) + 1
        if p_status in ("cooling", "dormant"):
            flagged_colleges.append(
                FlaggedCollegeItem(
                    id=c.id,
                    name=c.name,
                    code=c.code,
                    pulse_status=p_status,
                    days_remaining=int(p["days_remaining"]),
                )
            )

    deliv_by_mou: dict[UUID, list[MoUDeliverable]] = {}
    if mous:
        all_delivs = (
            await db.execute(select(MoUDeliverable).where(MoUDeliverable.mou_id.in_([m.id for m in mous])))
        ).scalars().all()
        for d in all_delivs:
            deliv_by_mou.setdefault(d.mou_id, []).append(d)

    muq_scores: list[int] = []
    flagged_mous: list[FlaggedMoUItem] = []
    zombie_mous = 0
    for m in mous:
        muq = compute_mou_muq(m, deliv_by_mou.get(m.id, []), today=today)
        muq_scores.append(int(muq["muq_score"]))
        cls = str(muq["muq_classification"])
        if cls == "zombie_mou":
            zombie_mous += 1
        if (
            cls in ("zombie_mou", "under_utilized")
            or m.status == MoUStatus.EXPIRING_SOON.value
            or (m.expiry_date - today).days <= 30
        ):
            flagged_mous.append(
                FlaggedMoUItem(
                    id=m.id,
                    mou_number=m.mou_number,
                    title=m.title,
                    status=m.status,
                    muq_classification=cls,
                    muq_score=int(muq["muq_score"]),
                    expiry_date=m.expiry_date,
                )
            )
    portfolio_avg_muq = round(sum(muq_scores) / len(muq_scores)) if muq_scores else 0

    student_filters = [Student.deleted_at.is_(None)]
    if allowed_ids is not None:
        student_filters.append(Student.college_id.in_(allowed_ids))
    students = (
        await db.execute(select(Student).where(*student_filters))
    ).scalars().all() if (allowed_ids is None or allowed_ids) else []
    resonance = compute_skill_resonance(list(colleges), list(students))

    enquiry_stage_counts: dict[str, int] = {}
    for e in enquiries:
        enquiry_stage_counts[e.status] = enquiry_stage_counts.get(e.status, 0) + 1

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
        portfolio_avg_muq=portfolio_avg_muq,
        zombie_mous=zombie_mous,
        cooling_or_dormant_colleges=len(flagged_colleges),
        skill_resonance_pct=int(resonance["skill_resonance_pct"]),
        top_untapped_skills=list(resonance["top_untapped_skills"]),
        flagged_mous=flagged_mous,
        flagged_colleges=flagged_colleges,
        pulse_distribution=pulse_dist,
        enquiry_stage_counts=enquiry_stage_counts,
        cached=False,
    )
    await _write_cache(cache_key, summary.model_dump(mode="json"))
    return summary


@router.post("/recompute-signals", response_model=RecomputeSignalsResponse)
async def recompute_portfolio_signals(
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[User, Depends(require_permission("colleges:write"))],
) -> RecomputeSignalsResponse:
    """Recalculate college health scores, evaluate MoUs, and invalidate dashboard cache."""
    colleges_updated = await refresh_all_college_scores(db)
    await db.commit()

    mous_count = (
        await db.execute(select(func.count()).select_from(MoU).where(MoU.deleted_at.is_(None)))
    ).scalar_one()
    overdue_fu = (
        await db.execute(
            select(func.count())
            .select_from(FollowUpActivity)
            .where(FollowUpActivity.deleted_at.is_(None), FollowUpActivity.status == ActivityStatus.OVERDUE.value)
        )
    ).scalar_one()

    client = create_redis_client()
    try:
        await client.delete(f"{DASHBOARD_CACHE_KEY}:{scope_cache_key(actor)}")
        await client.delete(f"{DASHBOARD_CACHE_KEY}:all")
    except Exception:
        pass
    finally:
        await client.aclose()

    return RecomputeSignalsResponse(
        colleges_updated=colleges_updated,
        mous_evaluated=mous_count,
        overdue_follow_ups=overdue_fu,
    )
