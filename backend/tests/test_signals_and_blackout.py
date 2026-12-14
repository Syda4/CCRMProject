"""Tests for Academic Pulse, Blackout Windows, MoU MUQ, Ball-In-Court, Activity Undo, and Dashboard Signals."""

from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy.sql import operators
from sqlalchemy.sql.elements import (
    BinaryExpression,
    BooleanClauseList,
    Cast,
    False_,
    Grouping,
    Null,
    True_,
)

from app.api.v1 import dashboard as dashboard_module
from app.core.database import get_db
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models.college import College, Department, InstitutionalContact
from app.models.enquiry import Enquiry, FollowUpActivity
from app.models.enums import ActivityStatus, ActivityType, EnquiryStatus, MoUStatus, Priority, UserRole
from app.models.event import Event, EventSession, Student, StudentEngagement
from app.models.mou import MoU, MoUDeliverable
from app.models.user import AuditLog, User
from app.services.signals import compute_academic_pulse, compute_mou_muq


class _StubResult:
    def __init__(self, rows: list[Any], count_val: int | None = None) -> None:
        self._rows = rows
        self._count_val = count_val

    def scalar_one_or_none(self) -> Any:
        return self._rows[0] if self._rows else None

    def scalar_one(self) -> Any:
        if self._count_val is not None:
            return self._count_val
        return self._rows[0] if self._rows else None

    def scalars(self) -> "_StubResult":
        return self

    def all(self) -> list[Any]:
        return self._rows


class _SignalAsyncSession:
    """In-memory async session covering models queried by signals, calendar, event, activity, and dashboard APIs."""

    def __init__(self, seed_objects: list[Any] | None = None) -> None:
        self.store: dict[type[Any], list[Any]] = {
            User: [],
            College: [],
            Department: [],
            InstitutionalContact: [],
            MoU: [],
            MoUDeliverable: [],
            Enquiry: [],
            FollowUpActivity: [],
            Event: [],
            EventSession: [],
            Student: [],
            StudentEngagement: [],
            AuditLog: [],
        }
        for obj in seed_objects or []:
            self.add(obj)

    def add(self, obj: Any) -> None:
        now = datetime.now(UTC)
        if getattr(obj, "id", None) is None:
            obj.id = uuid4()
        if hasattr(obj, "created_at") and getattr(obj, "created_at", None) is None:
            obj.created_at = now
        if hasattr(obj, "updated_at") and getattr(obj, "updated_at", None) is None:
            obj.updated_at = now
        if hasattr(obj, "version") and getattr(obj, "version", None) is None:
            obj.version = 1
        if hasattr(obj, "relationship_score") and getattr(obj, "relationship_score", None) is None:
            obj.relationship_score = 50
        if hasattr(obj, "completed_count") and getattr(obj, "completed_count", None) is None:
            obj.completed_count = 0
        if hasattr(obj, "accreditation_meta") and getattr(obj, "accreditation_meta", None) is None:
            obj.accreditation_meta = {}
        if hasattr(obj, "custom_fields") and getattr(obj, "custom_fields", None) is None:
            obj.custom_fields = {}
        if hasattr(obj, "form_schema") and getattr(obj, "form_schema", None) is None:
            obj.form_schema = []
        if hasattr(obj, "feedback_summary") and getattr(obj, "feedback_summary", None) is None:
            obj.feedback_summary = {}
        if hasattr(obj, "skills") and getattr(obj, "skills", None) is None:
            obj.skills = []
        if hasattr(obj, "status") and getattr(obj, "status", None) is None:
            obj.status = "active"
        bucket = self.store.setdefault(type(obj), [])
        if obj not in bucket:
            bucket.append(obj)

    async def flush(self) -> None:
        return None

    async def commit(self) -> None:
        return None

    async def refresh(self, obj: Any) -> None:
        if hasattr(obj, "updated_at"):
            obj.updated_at = datetime.now(UTC)

    async def execute(self, stmt: Any) -> _StubResult:
        desc = stmt.column_descriptions[0]
        is_count = desc["entity"] is None and "count" in str(desc["expr"]).lower()
        target_cls = desc["entity"] or stmt.get_final_froms()[0].entity_namespace
        rows = list(self.store.get(target_cls, []))

        for criterion in getattr(stmt, "_where_criteria", ()):
            rows = [r for r in rows if self._eval(r, criterion)]

        if is_count:
            return _StubResult([], count_val=len(rows))

        limit = getattr(stmt, "_limit_clause", None)
        offset = getattr(stmt, "_offset_clause", None)
        off_val = offset.value if offset is not None else 0
        lim_val = limit.value if limit is not None else len(rows)
        return _StubResult(rows[off_val : off_val + lim_val])

    def _resolve(self, row: Any, expr: Any) -> Any:
        if isinstance(expr, Null):
            return None
        if isinstance(expr, True_):
            return True
        if isinstance(expr, False_):
            return False
        if isinstance(expr, (Grouping, Cast)):
            return self._resolve(row, expr.element if hasattr(expr, "element") else expr.clause)
        if hasattr(expr, "value"):
            return expr.value
        key = getattr(expr, "key", None)
        if isinstance(key, str) and hasattr(row, key):
            return getattr(row, key)
        if hasattr(expr, "element"):
            return self._resolve(row, expr.element)
        return None

    def _eval(self, row: Any, expr: Any) -> bool:
        if isinstance(expr, Grouping):
            return self._eval(row, expr.element)
        if isinstance(expr, BooleanClauseList):
            res = [self._eval(row, c) for c in expr.clauses]
            return any(res) if expr.operator == operators.or_ else all(res)
        if isinstance(expr, BinaryExpression):
            op = expr.operator
            left = self._resolve(row, expr.left)
            if op == operators.is_:
                return left is self._resolve(row, expr.right)
            if op == operators.is_not:
                return left is not self._resolve(row, expr.right)
            if op == operators.eq:
                rhs = self._resolve(row, expr.right)
                return str(left) == str(rhs) if left is not None and rhs is not None else left == rhs
            if op == operators.ne:
                return str(left) != str(self._resolve(row, expr.right))
            if op == operators.lt:
                return left is not None and left < self._resolve(row, expr.right)
            if op == operators.le:
                return left is not None and left <= self._resolve(row, expr.right)
            if op == operators.ge:
                return left is not None and left >= self._resolve(row, expr.right)
            if op == operators.in_op:
                return left in (self._resolve(row, expr.right) or [])
            if op == operators.not_in_op:
                return left not in (self._resolve(row, expr.right) or [])
            if op == operators.ilike_op:
                rhs = str(self._resolve(row, expr.right) or "").strip("%").lower()
                return left is not None and rhs in str(left).lower()
        return True


def _seed_entities() -> tuple[User, User, College, MoU, Enquiry, FollowUpActivity]:
    now = datetime.now(UTC)
    today = date.today()
    pm = User(
        id=uuid4(),
        email="pm@ccrm.org",
        full_name="Partnership Manager",
        password_hash=hash_password("ManagerPass123!"),
        role=UserRole.PARTNERSHIP_MANAGER.value,
        is_active=True,
    )
    coord = User(
        id=uuid4(),
        email="coord@ccrm.org",
        full_name="Workshop Lead",
        password_hash=hash_password("CoordPass123!"),
        role=UserRole.COORDINATOR.value,
        is_active=True,
    )
    college = College(
        id=uuid4(),
        name="PSG College of Technology",
        code="PSG-04",
        college_type="engineering",
        tier="tier_1",
        status="active",
        city="Coimbatore",
        state="Tamil Nadu",
        country="India",
        account_owner_id=pm.id,
        accreditation_meta={
            "last_meaningful_touch_at": (now - timedelta(days=40)).isoformat(),
            "calendar_windows": [],
        },
        relationship_score=48,
    )
    zombie_mou = MoU(
        id=uuid4(),
        college_id=college.id,
        mou_number="MOU-2025-PSG-03",
        title="Applied AI Residency",
        mou_type="training",
        effective_date=today - timedelta(days=120),
        expiry_date=today + timedelta(days=245),
        auto_renew=False,
        notice_period_days=30,
        terms_metadata={},
        status=MoUStatus.ACTIVE.value,
        owner_id=pm.id,
    )
    deliv = MoUDeliverable(
        id=uuid4(),
        mou_id=zombie_mou.id,
        title="GenAI Bootcamp",
        deliverable_type="workshop",
        target_count=4,
        completed_count=0,
        status="pending",
    )
    enquiry = Enquiry(
        id=uuid4(),
        college_id=college.id,
        subject="Robotics & GenAI Revival Workshop",
        source="referral",
        enquiry_type="workshop",
        description="Proposal under discussion for robotics and GenAI workshops.",
        status=EnquiryStatus.PROPOSAL_SENT.value,
        priority=Priority.HIGH.value,
        assigned_to=pm.id,
        custom_fields={
            "ball_in_court": "corporate",
            "corporate_wait_days": 3,
            "college_wait_days": 6,
            "stage_entered_at": (now - timedelta(days=2)).isoformat(),
        },
    )
    activity = FollowUpActivity(
        id=uuid4(),
        college_id=college.id,
        enquiry_id=enquiry.id,
        activity_type=ActivityType.CALL.value,
        subject="On-campus faculty revival sync",
        scheduled_at=now + timedelta(days=1),
        status=ActivityStatus.SCHEDULED.value,
        owner_id=coord.id,
    )
    student = Student(
        id=uuid4(),
        college_id=college.id,
        roll_number="PSG26001",
        full_name="Karthik Iyer",
        email="karthik.iyer@psgtech.edu",
        skills=["Python", "GenAI", "Robotics"],
    )
    return pm, coord, college, zombie_mou, deliv, enquiry, activity, student


def test_calendar_window_crud_and_academic_pulse_blackout() -> None:
    pm, _, college, mou, deliv, enquiry, activity, student = _seed_entities()
    fake_db = _SignalAsyncSession([pm, college, mou, deliv, enquiry, activity, student])
    app.dependency_overrides[get_db] = lambda: fake_db
    try:
        client = TestClient(app)
        token = create_access_token(str(pm.id), pm.role)
        headers = {"Authorization": f"Bearer {token}"}

        today = date.today()
        create_res = client.post(
            f"/api/v1/colleges/{college.id}/calendar-windows",
            headers=headers,
            json={
                "label": "End-Sem Exams",
                "window_type": "exam",
                "start_date": (today - timedelta(days=1)).isoformat(),
                "end_date": (today + timedelta(days=5)).isoformat(),
            },
        )
        assert create_res.status_code == 201
        win_id = create_res.json()["id"]

        pulse = compute_academic_pulse(college)
        assert pulse["status"] == "blackout_paused"
        assert pulse["active_blackout"]["label"] == "End-Sem Exams"

        patch_res = client.patch(
            f"/api/v1/colleges/{college.id}/calendar-windows/{win_id}",
            headers=headers,
            json={"label": "End-Sem Theory Exams"},
        )
        assert patch_res.status_code == 200
        assert patch_res.json()["label"] == "End-Sem Theory Exams"

        del_res = client.delete(f"/api/v1/colleges/{college.id}/calendar-windows/{win_id}", headers=headers)
        assert del_res.status_code == 204

        recompute_res = client.post(f"/api/v1/colleges/{college.id}/recompute-pulse", headers=headers)
        assert recompute_res.status_code == 200
        assert recompute_res.json()["pulse"]["status"] == "active"
    finally:
        app.dependency_overrides.clear()


def test_event_creation_blackout_guard_409_and_override() -> None:
    pm, coord, college, mou, deliv, enquiry, activity, student = _seed_entities()
    today = date.today()
    college.accreditation_meta = {
        "last_meaningful_touch_at": datetime.now(UTC).isoformat(),
        "calendar_windows": [
            {
                "id": "win-exam-1",
                "label": "Mid-Sem Exams",
                "window_type": "exam",
                "start_date": (today + timedelta(days=2)).isoformat(),
                "end_date": (today + timedelta(days=6)).isoformat(),
            }
        ],
    }
    fake_db = _SignalAsyncSession([pm, coord, college, mou, deliv, enquiry, activity, student])
    app.dependency_overrides[get_db] = lambda: fake_db
    try:
        client = TestClient(app)
        token = create_access_token(str(coord.id), coord.role)
        headers = {"Authorization": f"Bearer {token}"}
        start_at = datetime.combine(today + timedelta(days=3), datetime.min.time(), tzinfo=UTC) + timedelta(hours=10)
        end_at = start_at + timedelta(hours=2)

        payload = {
            "college_id": str(college.id),
            "title": "Cloud Workshop",
            "event_type": "workshop",
            "mode": "on_campus",
            "start_at": start_at.isoformat(),
            "end_at": end_at.isoformat(),
            "override_blackout": False,
        }
        blocked = client.post("/api/v1/events", headers=headers, json=payload)
        assert blocked.status_code == 409
        detail = blocked.json()["detail"]
        assert len(detail["conflicts"]) == 1
        assert detail["conflicts"][0]["label"] == "Mid-Sem Exams"

        payload["override_blackout"] = True
        allowed = client.post("/api/v1/events", headers=headers, json=payload)
        assert allowed.status_code == 201
        assert allowed.json()["title"] == "Cloud Workshop"
    finally:
        app.dependency_overrides.clear()


def test_mou_muq_classification_and_list_endpoint() -> None:
    pm, _, college, mou, deliv, enquiry, activity, student = _seed_entities()
    today = date.today()
    strong_mou = MoU(
        id=uuid4(),
        college_id=college.id,
        mou_number="MOU-2026-PSG-99",
        title="Fast-Track AI Lab",
        mou_type="training",
        effective_date=today - timedelta(days=60),
        expiry_date=today + timedelta(days=305),
        auto_renew=False,
        notice_period_days=30,
        terms_metadata={},
        status=MoUStatus.ACTIVE.value,
        owner_id=pm.id,
    )
    strong_deliv = MoUDeliverable(
        id=uuid4(),
        mou_id=strong_mou.id,
        title="Lab Setup",
        deliverable_type="workshop",
        target_count=4,
        completed_count=3,
        status="in_progress",
    )
    assert compute_mou_muq(mou, [deliv], today=today)["muq_classification"] == "zombie_mou"
    assert compute_mou_muq(strong_mou, [strong_deliv], today=today)["muq_classification"] == "over_performing"

    fake_db = _SignalAsyncSession([pm, college, mou, deliv, strong_mou, strong_deliv])
    app.dependency_overrides[get_db] = lambda: fake_db
    try:
        client = TestClient(app)
        token = create_access_token(str(pm.id), pm.role)
        res = client.get("/api/v1/mous", headers={"Authorization": f"Bearer {token}"})
        assert res.status_code == 200
        by_num = {item["mou_number"]: item for item in res.json()["items"]}
        assert by_num["MOU-2025-PSG-03"]["muq_classification"] == "zombie_mou"
        assert by_num["MOU-2026-PSG-99"]["muq_classification"] == "over_performing"
    finally:
        app.dependency_overrides.clear()


def test_enquiry_ball_in_court_and_activity_complete_undo() -> None:
    pm, coord, college, mou, deliv, enquiry, activity, student = _seed_entities()
    original_touch = college.accreditation_meta["last_meaningful_touch_at"]
    fake_db = _SignalAsyncSession([pm, coord, college, mou, deliv, enquiry, activity, student])
    app.dependency_overrides[get_db] = lambda: fake_db
    try:
        client = TestClient(app)
        pm_headers = {"Authorization": f"Bearer {create_access_token(str(pm.id), pm.role)}"}

        patch_enq = client.patch(
            f"/api/v1/enquiries/{enquiry.id}",
            headers=pm_headers,
            json={"version": 1, "ball_in_court": "college"},
        )
        assert patch_enq.status_code == 200
        cf = patch_enq.json()["custom_fields"]
        assert cf["ball_in_court"] == "college"
        assert cf["corporate_wait_days"] >= 5

        complete_res = client.patch(
            f"/api/v1/activities/{activity.id}/complete",
            headers=pm_headers,
            json={"outcome": "positive", "refresh_pulse": True},
        )
        assert complete_res.status_code == 200
        comp_body = complete_res.json()
        assert comp_body["status"] == "completed"
        assert comp_body["pulse_refreshed"] is True
        assert comp_body["previous_college_touch_at"] == original_touch

        reopen_res = client.post(
            f"/api/v1/activities/{activity.id}/reopen",
            headers=pm_headers,
            json={"previous_college_touch_at": comp_body["previous_college_touch_at"]},
        )
        assert reopen_res.status_code == 200
        assert reopen_res.json()["status"] == "scheduled"
        assert college.accreditation_meta["last_meaningful_touch_at"] == original_touch
    finally:
        app.dependency_overrides.clear()


def test_dashboard_summary_signals_and_recompute_rbac(monkeypatch: Any) -> None:
    async def _no_cache(*_args: Any, **_kwargs: Any) -> None:
        return None

    monkeypatch.setattr(dashboard_module, "_read_cache", _no_cache)
    monkeypatch.setattr(dashboard_module, "_write_cache", _no_cache)

    pm, coord, college, mou, deliv, enquiry, activity, student = _seed_entities()
    fake_db = _SignalAsyncSession([pm, coord, college, mou, deliv, enquiry, activity, student])
    app.dependency_overrides[get_db] = lambda: fake_db
    try:
        client = TestClient(app)
        coord_headers = {"Authorization": f"Bearer {create_access_token(str(coord.id), coord.role)}"}
        pm_headers = {"Authorization": f"Bearer {create_access_token(str(pm.id), pm.role)}"}

        forbidden = client.post("/api/v1/dashboard/recompute-signals", headers=coord_headers)
        assert forbidden.status_code == 403

        allowed = client.post("/api/v1/dashboard/recompute-signals", headers=pm_headers)
        assert allowed.status_code == 200
        assert allowed.json()["colleges_updated"] == 1
        assert allowed.json()["mous_evaluated"] == 1

        summary = client.get("/api/v1/dashboard/summary", headers=pm_headers)
        assert summary.status_code == 200
        data = summary.json()
        assert data["zombie_mous"] == 1
        assert data["cooling_or_dormant_colleges"] == 1
        assert data["skill_resonance_pct"] >= 0
        assert len(data["flagged_mous"]) == 1
        assert len(data["flagged_colleges"]) == 1
    finally:
        app.dependency_overrides.clear()
