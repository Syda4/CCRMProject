"""Day 4 backend tests for Dashboard KPI aggregation, Redis caching, and rate limiting."""

from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.database import get_db
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models.college import College
from app.models.enquiry import Enquiry, FollowUpActivity
from app.models.enums import (
    ActivityStatus,
    ActivityType,
    CollegeStatus,
    CollegeTier,
    CollegeType,
    EnquirySource,
    EnquiryStatus,
    EnquiryType,
    EventMode,
    EventStatus,
    EventType,
    MoUStatus,
    MoUType,
    UserRole,
)
from app.models.event import Event, StudentEngagement
from app.models.mou import MoU
from app.models.user import User


class _StubResult:
    def __init__(self, rows: list[Any], count_val: int | None = None) -> None:
        self._rows = rows
        self._count_val = count_val

    def scalar_one_or_none(self) -> Any:
        return self._rows[0] if self._rows else None

    def scalar_one(self) -> Any:
        return self._count_val if self._count_val is not None else self._rows[0]

    def scalars(self) -> "_StubResult":
        return self

    def all(self) -> list[Any]:
        return self._rows


class _DashboardAsyncSession:
    def __init__(self, data: dict[type[Any], list[Any]]) -> None:
        self.data = data

    async def execute(self, stmt: Any) -> _StubResult:
        desc = stmt.column_descriptions[0]
        is_count = desc["entity"] is None and "count" in str(desc["expr"]).lower()
        target_cls = desc["entity"] or stmt.get_final_froms()[0].entity_namespace
        rows = list(self.data.get(target_cls, []))
        if hasattr(target_cls, "deleted_at"):
            rows = [r for r in rows if getattr(r, "deleted_at", None) is None]
        if is_count:
            return _StubResult([], count_val=len(rows))
        return _StubResult(rows)


def test_dashboard_summary_kpis_and_cache(monkeypatch) -> None:
    now = datetime.now(UTC)
    today = date.today()
    user = User(
        id=uuid4(),
        email="admin@ccrm.org",
        full_name="Admin",
        password_hash=hash_password("Pass1234!"),
        role=UserRole.ADMIN.value,
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    c1 = College(
        id=uuid4(),
        name="Top Tech",
        code="TOP-01",
        college_type=CollegeType.ENGINEERING.value,
        tier=CollegeTier.STRATEGIC.value,
        status=CollegeStatus.ACTIVE.value,
        city="Chennai",
        state="TN",
        country="India",
        relationship_score=92,
        account_owner_id=user.id,
        created_at=now,
        updated_at=now,
    )
    m1 = MoU(
        id=uuid4(),
        college_id=c1.id,
        mou_number="MOU-1",
        title="Expiring MoU",
        mou_type=MoUType.TRAINING.value,
        status=MoUStatus.EXPIRING_SOON.value,
        effective_date=today - timedelta(days=300),
        expiry_date=today + timedelta(days=5),
        owner_id=user.id,
        created_at=now,
        updated_at=now,
    )
    e1 = Enquiry(
        id=uuid4(),
        college_id=c1.id,
        source=EnquirySource.WEBSITE.value,
        enquiry_type=EnquiryType.MOU_INQUIRY.value,
        subject="Overdue Enquiry",
        description="Pending response",
        status=EnquiryStatus.NEW.value,
        sla_due_at=now - timedelta(hours=3),
        created_at=now,
        updated_at=now,
    )
    a1 = FollowUpActivity(
        id=uuid4(),
        college_id=c1.id,
        activity_type=ActivityType.CALL.value,
        subject="Renewal call",
        status=ActivityStatus.SCHEDULED.value,
        owner_id=user.id,
        created_at=now,
        updated_at=now,
    )
    ev1 = Event(
        id=uuid4(),
        college_id=c1.id,
        title="Upcoming Cloud Workshop",
        event_type=EventType.WORKSHOP.value,
        mode=EventMode.ON_CAMPUS.value,
        start_at=now + timedelta(days=3),
        end_at=now + timedelta(days=3, hours=4),
        status=EventStatus.REGISTRATION_OPEN.value,
        organizer_id=user.id,
        created_at=now,
        updated_at=now,
    )
    eng1 = StudentEngagement(id=uuid4(), student_id=uuid4(), event_id=ev1.id)

    session = _DashboardAsyncSession(
        {
            User: [user],
            College: [c1],
            MoU: [m1],
            Enquiry: [e1],
            FollowUpActivity: [a1],
            Event: [ev1],
            StudentEngagement: [eng1],
        }
    )

    fake_cache: dict[str, str] = {}

    class _FakeRedis:
        async def get(self, key: str):
            return fake_cache.get(key)

        async def set(self, key: str, value: str, ex: int | None = None):
            fake_cache[key] = value

        def pipeline(self):
            return self

        def incr(self, key: str):
            return self

        def ttl(self, key: str):
            return self

        async def execute(self):
            return [1, 60]

        async def expire(self, key: str, ttl: int) -> None:
            return None

        async def aclose(self) -> None:
            return None

    monkeypatch.setattr("app.api.v1.dashboard.create_redis_client", lambda: _FakeRedis())
    monkeypatch.setattr("app.core.rate_limit.create_redis_client", lambda: _FakeRedis())

    async def _override():
        yield session

    app.dependency_overrides[get_db] = _override
    client = TestClient(app)
    try:
        headers = {"Authorization": f"Bearer {create_access_token(str(user.id), user.role)}"}
        first = client.get("/api/v1/dashboard/summary", headers=headers)
        assert first.status_code == 200
        body = first.json()
        assert body["cached"] is False
        assert body["total_colleges"] == 1
        assert body["avg_relationship_score"] == 92.0
        assert body["mou_radar"]["expiring_7d"] == 1
        assert body["overdue_sla_enquiries"] == 1
        assert body["scheduled_follow_ups"] == 1
        assert body["upcoming_events"] == 1
        assert body["total_student_engagements"] == 1

        # Second hit returns cached=True
        second = client.get("/api/v1/dashboard/summary", headers=headers)
        assert second.status_code == 200
        assert second.json()["cached"] is True
    finally:
        app.dependency_overrides.clear()
