"""Portfolio intelligence signals: Academic Pulse, Blackout Windows, MoU MUQ, Wait Days, and Skill Resonance."""

from datetime import UTC, date, datetime
from typing import Any
from uuid import uuid4

from app.models.college import College
from app.models.enquiry import Enquiry
from app.models.enums import MoUStatus
from app.models.event import Student
from app.models.mou import MoU, MoUDeliverable

BLACKOUT_WINDOW_TYPES = frozenset({"exam", "vacation"})
PULSE_WINDOW_DAYS = 30
COOLING_THRESHOLD_DAYS = 12


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _parse_date(raw: Any) -> date | None:
    if isinstance(raw, date) and not isinstance(raw, datetime):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            return date.fromisoformat(raw.strip()[:10])
        except ValueError:
            return None
    return None


def _parse_dt(raw: Any) -> datetime | None:
    if isinstance(raw, datetime):
        return _ensure_utc(raw)
    if isinstance(raw, str) and raw.strip():
        try:
            return _ensure_utc(datetime.fromisoformat(raw.strip().replace("Z", "+00:00")))
        except ValueError:
            return None
    return None


def get_calendar_windows(college: College) -> list[dict[str, Any]]:
    """Return normalized academic calendar windows from College.accreditation_meta."""
    meta = college.accreditation_meta if isinstance(college.accreditation_meta, dict) else {}
    raw_windows = meta.get("calendar_windows")
    if not isinstance(raw_windows, list):
        return []
    return [dict(w) for w in raw_windows if isinstance(w, dict)]


def find_blackout_conflicts(
    college: College,
    start_at: datetime,
    end_at: datetime,
) -> list[dict[str, Any]]:
    """Return any exam/vacation blackout windows overlapping the candidate event range."""
    ev_start = _ensure_utc(start_at).date()
    ev_end = _ensure_utc(end_at).date()
    conflicts: list[dict[str, Any]] = []
    for win in get_calendar_windows(college):
        w_type = str(win.get("window_type", "")).lower()
        if w_type not in BLACKOUT_WINDOW_TYPES:
            continue
        w_start = _parse_date(win.get("start_date"))
        w_end = _parse_date(win.get("end_date"))
        if w_start is None or w_end is None:
            continue
        if ev_start <= w_end and ev_end >= w_start:
            conflicts.append(
                {
                    "id": str(win.get("id", "")),
                    "label": str(win.get("label", "Academic Blackout")),
                    "window_type": w_type,
                    "start_date": w_start.isoformat(),
                    "end_date": w_end.isoformat(),
                }
            )
    return conflicts


def compute_academic_pulse(college: College, *, now: datetime | None = None) -> dict[str, Any]:
    """Compute 30-day Academic Pulse countdown, status, and active blackout pause info."""
    ref_now = _ensure_utc(now or datetime.now(UTC))
    today = ref_now.date()
    meta = college.accreditation_meta if isinstance(college.accreditation_meta, dict) else {}

    active_blackout: dict[str, Any] | None = None
    for win in get_calendar_windows(college):
        w_type = str(win.get("window_type", "")).lower()
        if w_type not in BLACKOUT_WINDOW_TYPES:
            continue
        w_start = _parse_date(win.get("start_date"))
        w_end = _parse_date(win.get("end_date"))
        if w_start is not None and w_end is not None and w_start <= today <= w_end:
            active_blackout = {
                "id": str(win.get("id", "")),
                "label": str(win.get("label", "Blackout Window")),
                "window_type": w_type,
                "start_date": w_start.isoformat(),
                "end_date": w_end.isoformat(),
            }
            break

    last_touch = (
        _parse_dt(meta.get("last_meaningful_touch_at"))
        or ( _ensure_utc(college.created_at) if getattr(college, "created_at", None) else ref_now )
    )
    elapsed_days = max(0, (ref_now.date() - last_touch.date()).days)
    days_remaining = max(0, PULSE_WINDOW_DAYS - elapsed_days)

    if active_blackout is not None:
        pulse_status = "blackout_paused"
    elif days_remaining == 0:
        pulse_status = "dormant"
    elif days_remaining < COOLING_THRESHOLD_DAYS:
        pulse_status = "cooling"
    else:
        pulse_status = "active"

    return {
        "status": pulse_status,
        "days_remaining": days_remaining,
        "last_touch_at": last_touch.isoformat(),
        "active_blackout": active_blackout,
    }


def upsert_college_touch(college: College, touch_at: datetime | None = None) -> str | None:
    """Update College.accreditation_meta.last_meaningful_touch_at and return previous ISO value."""
    meta = dict(college.accreditation_meta) if isinstance(college.accreditation_meta, dict) else {}
    previous = meta.get("last_meaningful_touch_at")
    meta["last_meaningful_touch_at"] = _ensure_utc(touch_at or datetime.now(UTC)).isoformat()
    college.accreditation_meta = meta
    return str(previous) if previous is not None else None


def restore_college_touch(college: College, previous_iso: str | None) -> None:
    """Restore College.accreditation_meta.last_meaningful_touch_at during activity undo."""
    meta = dict(college.accreditation_meta) if isinstance(college.accreditation_meta, dict) else {}
    if previous_iso is None:
        meta.pop("last_meaningful_touch_at", None)
    else:
        meta["last_meaningful_touch_at"] = previous_iso
    college.accreditation_meta = meta


def add_calendar_window(
    college: College,
    *,
    label: str,
    window_type: str,
    start_date: date,
    end_date: date,
) -> dict[str, Any]:
    """Append a calendar window entry to College.accreditation_meta."""
    meta = dict(college.accreditation_meta) if isinstance(college.accreditation_meta, dict) else {}
    windows = get_calendar_windows(college)
    new_win = {
        "id": str(uuid4()),
        "label": label.strip(),
        "window_type": window_type.lower(),
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
    }
    windows.append(new_win)
    meta["calendar_windows"] = windows
    college.accreditation_meta = meta
    return new_win


def update_calendar_window(
    college: College,
    window_id: str,
    *,
    label: str | None = None,
    window_type: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
) -> dict[str, Any] | None:
    """Update a calendar window on College.accreditation_meta or return None if missing."""
    meta = dict(college.accreditation_meta) if isinstance(college.accreditation_meta, dict) else {}
    windows = get_calendar_windows(college)
    updated: dict[str, Any] | None = None
    for win in windows:
        if str(win.get("id")) == window_id:
            if label is not None:
                win["label"] = label.strip()
            if window_type is not None:
                win["window_type"] = window_type.lower()
            if start_date is not None:
                win["start_date"] = start_date.isoformat()
            if end_date is not None:
                win["end_date"] = end_date.isoformat()
            updated = dict(win)
            break
    if updated is not None:
        meta["calendar_windows"] = windows
        college.accreditation_meta = meta
    return updated


def delete_calendar_window(college: College, window_id: str) -> bool:
    """Remove a calendar window from College.accreditation_meta."""
    meta = dict(college.accreditation_meta) if isinstance(college.accreditation_meta, dict) else {}
    windows = get_calendar_windows(college)
    remaining = [w for w in windows if str(w.get("id")) != window_id]
    if len(remaining) == len(windows):
        return False
    meta["calendar_windows"] = remaining
    college.accreditation_meta = meta
    return True


def compute_mou_muq(
    mou: MoU,
    deliverables: list[MoUDeliverable],
    *,
    today: date | None = None,
) -> dict[str, Any]:
    """Calculate MoU Utilization Quotient (MUQ) pacing score and classification."""
    ref_today = today or date.today()
    total_days = max(1, (mou.expiry_date - mou.effective_date).days)
    elapsed_days = max(0, min(total_days, (ref_today - mou.effective_date).days))
    elapsed_pct = round((elapsed_days / total_days) * 100)

    target_sum = sum(d.target_count for d in deliverables if d.target_count > 0)
    completed_sum = sum(min(d.completed_count, d.target_count) for d in deliverables if d.target_count > 0)
    execution_pct = round((completed_sum / target_sum) * 100) if target_sum > 0 else 0

    is_active_window = mou.status in (MoUStatus.ACTIVE.value, MoUStatus.EXPIRING_SOON.value)
    if completed_sum == 0 and elapsed_days >= 60 and is_active_window:
        return {
            "muq_score": 0,
            "muq_classification": "zombie_mou",
            "execution_pct": execution_pct,
            "elapsed_pct": elapsed_pct,
        }
    if completed_sum == 0:
        return {
            "muq_score": 0,
            "muq_classification": "not_started",
            "execution_pct": execution_pct,
            "elapsed_pct": elapsed_pct,
        }

    baseline_elapsed = max(10, elapsed_pct)
    score = min(200, round((execution_pct / baseline_elapsed) * 100))
    if score >= 115:
        classification = "over_performing"
    elif score >= 75:
        classification = "on_pulse"
    else:
        classification = "under_utilized"

    return {
        "muq_score": score,
        "muq_classification": classification,
        "execution_pct": execution_pct,
        "elapsed_pct": elapsed_pct,
    }


def apply_ball_in_court_update(
    enquiry: Enquiry,
    *,
    next_status: str | None = None,
    next_ball_in_court: str | None = None,
    now: datetime | None = None,
) -> None:
    """Accumulate Corporate vs College wait days on Enquiry.custom_fields across transitions."""
    ref_now = _ensure_utc(now or datetime.now(UTC))
    cf = dict(enquiry.custom_fields) if isinstance(enquiry.custom_fields, dict) else {}

    current_bic = str(cf.get("ball_in_court") or "corporate").lower()
    entered_at = _parse_dt(cf.get("stage_entered_at")) or _ensure_utc(
        enquiry.created_at if getattr(enquiry, "created_at", None) else ref_now
    )
    elapsed_days = round(max(0.0, (ref_now - entered_at).total_seconds() / 86400.0), 1)

    corp_wait = float(cf.get("corporate_wait_days", 0.0) or 0.0)
    college_wait = float(cf.get("college_wait_days", 0.0) or 0.0)
    stage_breakdown = dict(cf.get("stage_wait_breakdown") or {})

    if next_status is not None or next_ball_in_court is not None:
        if current_bic == "college":
            college_wait = round(college_wait + elapsed_days, 1)
        else:
            corp_wait = round(corp_wait + elapsed_days, 1)
        stage_key = f"{enquiry.status}:{current_bic}"
        stage_breakdown[stage_key] = round(float(stage_breakdown.get(stage_key, 0.0)) + elapsed_days, 1)
        cf["stage_entered_at"] = ref_now.isoformat()

    cf["ball_in_court"] = (next_ball_in_court or current_bic).lower()
    cf["corporate_wait_days"] = corp_wait
    cf["college_wait_days"] = college_wait
    cf["stage_wait_breakdown"] = stage_breakdown
    enquiry.custom_fields = cf


def compute_skill_resonance(colleges: list[College], students: list[Student]) -> dict[str, Any]:
    """Compute portfolio skill alignment between corporate demand and campus supply."""
    demanded: set[str] = set()
    offered: set[str] = set()
    for c in colleges:
        meta = c.accreditation_meta if isinstance(c.accreditation_meta, dict) else {}
        for sk in meta.get("demanded_skills") or []:
            if isinstance(sk, str) and sk.strip():
                demanded.add(sk.strip())
        for sk in meta.get("offered_skills") or []:
            if isinstance(sk, str) and sk.strip():
                offered.add(sk.strip())
    for st in students:
        for sk in st.skills or []:
            if isinstance(sk, str) and sk.strip():
                offered.add(sk.strip())

    if not demanded:
        return {"skill_resonance_pct": 100 if offered else 0, "top_untapped_skills": []}

    offered_lower = {s.lower() for s in offered}
    matched = [s for s in demanded if s.lower() in offered_lower]
    untapped = sorted([s for s in demanded if s.lower() not in offered_lower])
    pct = round((len(matched) / len(demanded)) * 100)
    return {"skill_resonance_pct": pct, "top_untapped_skills": untapped[:6]}
