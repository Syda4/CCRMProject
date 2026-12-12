"""Day 3 tests for Events, Sessions, Engagements, Certificates, Roster Ingestion, Alerts, Scoring, and Celery."""

from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import openpyxl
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
    DeliverableType,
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
from app.models.event import Event, EventSession, Student, StudentEngagement
from app.models.mou import MoU, MoUAlertLog, MoUDeliverable
from app.models.operations import Notification, RosterImportJob
from app.models.user import AuditLog, User
from app.services.alerts import check_enquiry_slas, check_mou_expiries, send_follow_up_reminders
from app.services.roster import process_roster_import_job
from app.services.scoring import refresh_all_college_scores
from app.workers.celery_app import celery_app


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


class _Day3AsyncSession:
    """In-memory async session supporting Day 3 ORM models and JSONB queries."""

    def __init__(self, seed_objects: list[Any] | None = None) -> None:
        self.store: dict[type[Any], list[Any]] = {
            User: [],
            College: [],
            MoU: [],
            MoUDeliverable: [],
            MoUAlertLog: [],
            Enquiry: [],
            FollowUpActivity: [],
            Event: [],
            EventSession: [],
            Student: [],
            StudentEngagement: [],
            RosterImportJob: [],
            Notification: [],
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
        if hasattr(obj, "completed_count") and getattr(obj, "completed_count", None) is None:
            obj.completed_count = 0
        if hasattr(obj, "total_rows") and getattr(obj, "total_rows", None) is None:
            obj.total_rows = 0
        if hasattr(obj, "success_rows") and getattr(obj, "success_rows", None) is None:
            obj.success_rows = 0
        if hasattr(obj, "failed_rows") and getattr(obj, "failed_rows", None) is None:
            obj.failed_rows = 0
        if hasattr(obj, "is_read") and getattr(obj, "is_read", None) is None:
            obj.is_read = False
        if hasattr(obj, "feedback_summary") and getattr(obj, "feedback_summary", None) is None:
            obj.feedback_summary = {}
        if hasattr(obj, "form_schema") and getattr(obj, "form_schema", None) is None:
            obj.form_schema = []
        if hasattr(obj, "error_report") and getattr(obj, "error_report", None) is None:
            obj.error_report = []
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
            if op == operators.contains_op or getattr(op, "opstring", None) == "@>":
                rhs = self._resolve(row, expr.right)
                if isinstance(left, list) and isinstance(rhs, list):
                    return all(item in left for item in rhs)
                return False
            if op == operators.ilike_op:
                rhs = str(self._resolve(row, expr.right) or "").strip("%").lower()
                return left is not None and rhs in str(left).lower()
        return True


def _build_base_fixtures() -> tuple[User, College, MoU, MoUDeliverable]:
    now = datetime.now(UTC)
    today = date.today()
    coord = User(
        id=uuid4(),
        email="coord@ccrm.org",
        full_name="Workshop Lead",
        password_hash=hash_password("Pass1234!"),
        role=UserRole.COORDINATOR.value,
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    college = College(
        id=uuid4(),
        name="Delta Engineering College",
        code="DELTA-01",
        college_type=CollegeType.ENGINEERING.value,
        tier=CollegeTier.STRATEGIC.value,
        status=CollegeStatus.ACTIVE.value,
        city="Coimbatore",
        state="Tamil Nadu",
        country="India",
        relationship_score=50,
        account_owner_id=coord.id,
        created_at=now,
        updated_at=now,
    )
    mou = MoU(
        id=uuid4(),
        college_id=college.id,
        mou_number="CCRM-MOU-2026-300",
        title="Annual Skill Lab MoU",
        mou_type=MoUType.TRAINING.value,
        status=MoUStatus.ACTIVE.value,
        effective_date=today - timedelta(days=10),
        expiry_date=today + timedelta(days=25),
        owner_id=coord.id,
        version=1,
        created_at=now,
        updated_at=now,
    )
    deliverable = MoUDeliverable(
        id=uuid4(),
        mou_id=mou.id,
        title="Python Full-Stack Workshops",
        deliverable_type=DeliverableType.WORKSHOP.value,
        target_count=2,
        completed_count=0,
    )
    return coord, college, mou, deliverable


def _client(session: _Day3AsyncSession) -> TestClient:
    async def _override():
        yield session

    app.dependency_overrides[get_db] = _override
    return TestClient(app)


def test_events_sessions_deliverable_credit_engagements_and_certificates() -> None:
    coord, college, mou, deliverable = _build_base_fixtures()
    session = _Day3AsyncSession([coord, college, mou, deliverable])
    client = _client(session)
    try:
        headers = {"Authorization": f"Bearer {create_access_token(str(coord.id), coord.role)}"}
        start = datetime.now(UTC) + timedelta(days=2)

        # Create event with nested session and required custom form field
        evt_resp = client.post(
            "/api/v1/events",
            headers=headers,
            json={
                "college_id": str(college.id),
                "mou_id": str(mou.id),
                "deliverable_id": str(deliverable.id),
                "title": "FastAPI Architecture Workshop",
                "event_type": "workshop",
                "mode": "on_campus",
                "start_at": start.isoformat(),
                "end_at": (start + timedelta(hours=4)).isoformat(),
                "capacity": 1,
                "status": "registration_open",
                "form_schema": [{"name": "laptop_os", "required": True}],
                "sessions": [
                    {
                        "title": "Async SQLAlchemy Deep Dive",
                        "speaker_name": "Ragav",
                        "track_name": "Main Hall",
                        "session_start": start.isoformat(),
                        "session_end": (start + timedelta(hours=2)).isoformat(),
                    }
                ],
            },
        )
        assert evt_resp.status_code == 201
        event_id = evt_resp.json()["id"]
        assert len(evt_resp.json()["sessions"]) == 1

        # Create 2 students
        s1_id = client.post(
            "/api/v1/students",
            headers=headers,
            json={
                "college_id": str(college.id),
                "roll_number": "23CS001",
                "full_name": "Asha Kumar",
                "email": "asha@delta.edu",
                "graduation_year": 2027,
                "cgpa": "8.95",
                "skills": ["Python", "FastAPI"],
            },
        ).json()["id"]
        s2_id = client.post(
            "/api/v1/students",
            headers=headers,
            json={
                "college_id": str(college.id),
                "roll_number": "23CS002",
                "full_name": "Vikram Rao",
                "email": "vikram@delta.edu",
                "graduation_year": 2027,
                "skills": ["React"],
            },
        ).json()["id"]

        # Skill filter returns only Asha
        py_students = client.get("/api/v1/students?skill=Python", headers=headers).json()
        assert py_students["total"] == 1

        # Missing required form_schema field -> 422
        missing_ans = client.post(
            f"/api/v1/events/{event_id}/registrations",
            headers=headers,
            json={"student_id": s1_id, "submission_answers": {}},
        )
        assert missing_ans.status_code == 422

        # Register 1st student -> registered; 2nd student -> waitlisted (capacity=1)
        r1 = client.post(
            f"/api/v1/events/{event_id}/registrations",
            headers=headers,
            json={"student_id": s1_id, "submission_answers": {"laptop_os": "Windows"}},
        )
        assert r1.status_code == 201
        assert r1.json()["registration_status"] == "registered"
        eng1_id = r1.json()["id"]

        # Duplicate registration -> 409
        assert (
            client.post(
                f"/api/v1/events/{event_id}/registrations",
                headers=headers,
                json={"student_id": s1_id, "submission_answers": {"laptop_os": "Windows"}},
            ).status_code
            == 409
        )

        r2 = client.post(
            f"/api/v1/events/{event_id}/registrations",
            headers=headers,
            json={"student_id": s2_id, "submission_answers": {"laptop_os": "Linux"}},
        )
        assert r2.status_code == 201
        assert r2.json()["registration_status"] == "waitlisted"
        eng2_id = r2.json()["id"]

        # Mark attendance + score, then issue certificate & verify publicly
        att = client.patch(
            f"/api/v1/engagements/{eng1_id}/attendance",
            headers=headers,
            json={"registration_status": "attended", "assessment_score": "94.50"},
        )
        assert att.status_code == 200
        assert att.json()["registration_status"] == "attended"

        cert = client.post(f"/api/v1/engagements/{eng1_id}/certificate", headers=headers)
        assert cert.status_code == 200
        code = cert.json()["certificate_code"]
        assert code.startswith("CCRM-")

        verify = client.get(f"/api/v1/certificates/{code}")
        assert verify.status_code == 200
        assert verify.json()["student_name"] == "Asha Kumar"
        assert verify.json()["college_name"] == "Delta Engineering College"

        # Submit feedback (5 and 4) -> recalculates Event.feedback_summary (avg=4.5, nps=50, responses=2)
        client.post(
            f"/api/v1/engagements/{eng1_id}/feedback",
            headers=headers,
            json={"feedback_rating": 5, "feedback_comment": "Great hands-on lab!"},
        )
        client.post(
            f"/api/v1/engagements/{eng2_id}/feedback",
            headers=headers,
            json={"feedback_rating": 4, "feedback_comment": "Very informative."},
        )

        # Completing event auto-credits linked MoUDeliverable (0 -> 1, in_progress)
        done_evt = client.patch(
            f"/api/v1/events/{event_id}",
            headers=headers,
            json={"status": "completed"},
        )
        assert done_evt.status_code == 200
        assert done_evt.json()["feedback_summary"] == {"avg_rating": 4.5, "nps": 50, "responses": 2}
        assert deliverable.completed_count == 1
        assert deliverable.status == "in_progress"
    finally:
        app.dependency_overrides.clear()


async def test_roster_import_csv_and_xlsx_pipeline(tmp_path: Path, monkeypatch) -> None:
    coord, college, _mou, _deliverable = _build_base_fixtures()
    session = _Day3AsyncSession([coord, college])

    # Create sample event for auto-enrollment
    now = datetime.now(UTC)
    evt = Event(
        id=uuid4(),
        college_id=college.id,
        title="Campus Python Bootcamp",
        event_type=EventType.WORKSHOP.value,
        mode=EventMode.ON_CAMPUS.value,
        start_at=now + timedelta(days=5),
        end_at=now + timedelta(days=5, hours=4),
        status=EventStatus.REGISTRATION_OPEN.value,
        organizer_id=coord.id,
    )
    session.add(evt)

    # Patch storage dir and Celery dispatch for deterministic offline test
    import app.api.v1.rosters as rosters_module

    monkeypatch.setattr(rosters_module, "IMPORT_STORAGE_DIR", tmp_path)
    monkeypatch.setattr(rosters_module, "enqueue_roster_job", lambda jid: f"celery-{jid}")

    client = _client(session)
    try:
        headers = {"Authorization": f"Bearer {create_access_token(str(coord.id), coord.role)}"}
        csv_bytes = (
            "roll_number,full_name,email,graduation_year,cgpa,skills\n"
            "23IT001,Divya S,divya@delta.edu,2027,9.10,\"Python,SQL\"\n"
            "23IT002,Kiran M,bad-email,2027,8.00,Java\n"
            "23IT001,Dup Row,dup@delta.edu,2027,8.50,Python\n"
            "23IT003,Neha P,neha@delta.edu,2026,8.75,\"React,TypeScript\"\n"
        ).encode("utf-8")

        upload = client.post(
            f"/api/v1/colleges/{college.id}/roster-imports?event_id={evt.id}",
            headers=headers,
            files={"file": ("students.csv", csv_bytes, "text/csv")},
        )
        assert upload.status_code == 202
        job_id = upload.json()["id"]

        # Execute worker service against the saved CSV
        job = await process_roster_import_job(session, UUID(job_id))
        assert job.status == "partial_failure"
        assert job.total_rows == 4
        assert job.success_rows == 2
        assert job.failed_rows == 2
        assert len(job.error_report) == 2
        assert len(session.store[Student]) == 2
        assert len(session.store[StudentEngagement]) == 2

        # Notification created for uploader and retrievable via /api/v1/notifications
        notifs = client.get("/api/v1/notifications?unread_only=true", headers=headers)
        assert notifs.status_code == 200
        assert notifs.json()["unread_count"] == 1
        n_id = notifs.json()["items"][0]["id"]
        assert client.patch(f"/api/v1/notifications/{n_id}/read", headers=headers).json()["is_read"] is True

        # Verify XLSX ingestion works cleanly too
        xlsx_path = tmp_path / "batch.xlsx"
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["roll_number", "full_name", "email", "graduation_year", "cgpa", "skills"])
        ws.append(["23IT004", "Arjun V", "arjun@delta.edu", 2027, 9.2, "Go,PostgreSQL"])
        wb.save(xlsx_path)

        xlsx_job = RosterImportJob(
            id=uuid4(),
            college_id=college.id,
            event_id=None,
            uploaded_by=coord.id,
            celery_task_id="xlsx-task-1",
            file_url=str(xlsx_path),
            status="queued",
        )
        session.add(xlsx_job)
        done_xlsx = await process_roster_import_job(session, xlsx_job.id)
        assert done_xlsx.status == "completed"
        assert done_xlsx.success_rows == 1
        assert len(session.store[Student]) == 3

        # Empty roster upload rejected (422)
        empty_resp = client.post(
            f"/api/v1/colleges/{college.id}/roster-imports",
            headers=headers,
            files={"file": ("empty.csv", b"", "text/csv")},
        )
        assert empty_resp.status_code == 422
    finally:
        app.dependency_overrides.clear()


def test_cross_college_student_registration_rejected() -> None:
    coord, college, _mou, _deliverable = _build_base_fixtures()
    now = datetime.now(UTC)
    other_college = College(
        id=uuid4(),
        name="Other Institute",
        code="OTHER-01",
        college_type=CollegeType.ENGINEERING.value,
        tier=CollegeTier.TIER_1.value,
        status=CollegeStatus.ACTIVE.value,
        city="Pune",
        state="Maharashtra",
        country="India",
        account_owner_id=coord.id,
        created_at=now,
        updated_at=now,
    )
    foreign_student = Student(
        id=uuid4(),
        college_id=other_college.id,
        roll_number="OT001",
        full_name="Foreign Student",
        email="f@other.edu",
        graduation_year=2027,
        skills=[],
        created_at=now,
        updated_at=now,
    )
    evt = Event(
        id=uuid4(),
        college_id=college.id,
        title="Host College Workshop",
        event_type=EventType.WORKSHOP.value,
        mode=EventMode.ON_CAMPUS.value,
        start_at=now + timedelta(days=1),
        end_at=now + timedelta(days=1, hours=3),
        status=EventStatus.REGISTRATION_OPEN.value,
        organizer_id=coord.id,
        created_at=now,
        updated_at=now,
    )
    session = _Day3AsyncSession([coord, college, other_college, foreign_student, evt])
    client = _client(session)
    try:
        headers = {"Authorization": f"Bearer {create_access_token(str(coord.id), coord.role)}"}
        resp = client.post(
            f"/api/v1/events/{evt.id}/registrations",
            headers=headers,
            json={"student_id": str(foreign_student.id), "submission_answers": {}},
        )
        assert resp.status_code == 422
    finally:
        app.dependency_overrides.clear()


async def test_celery_alerts_sla_reminders_scoring_and_beat_schedule() -> None:
    coord, college, mou, deliverable = _build_base_fixtures()
    deliverable.completed_count = 1  # 50% fulfillment -> 20/40 pts

    now = datetime.now(UTC)
    past_due_enquiry = Enquiry(
        id=uuid4(),
        college_id=college.id,
        source=EnquirySource.WEBSITE.value,
        enquiry_type=EnquiryType.MOU_INQUIRY.value,
        subject="Overdue MoU Review",
        description="Needs response",
        status=EnquiryStatus.QUALIFIED.value,
        assigned_to=coord.id,
        sla_due_at=now - timedelta(hours=2),
    )
    due_followup = FollowUpActivity(
        id=uuid4(),
        college_id=college.id,
        activity_type=ActivityType.CALL.value,
        subject="Call TPO about workshop",
        next_follow_up_at=now - timedelta(minutes=30),
        status=ActivityStatus.SCHEDULED.value,
        owner_id=coord.id,
    )
    completed_followup = FollowUpActivity(
        id=uuid4(),
        college_id=college.id,
        activity_type=ActivityType.MEETING.value,
        subject="Quarterly sync",
        status=ActivityStatus.COMPLETED.value,
        completed_at=now - timedelta(days=5),  # <= 14d -> 25/25 pts
        owner_id=coord.id,
    )
    recent_event = Event(
        id=uuid4(),
        college_id=college.id,
        title="Recent Hackathon",
        event_type=EventType.HACKATHON.value,
        mode=EventMode.HYBRID.value,
        start_at=now - timedelta(days=10),
        end_at=now - timedelta(days=9),
        status=EventStatus.COMPLETED.value,
        organizer_id=coord.id,
        feedback_summary={"avg_rating": 5.0, "nps": 100, "responses": 40},  # 15/15 pts
    )

    session = _Day3AsyncSession(
        [coord, college, mou, deliverable, past_due_enquiry, due_followup, completed_followup, recent_event]
    )

    # Idempotent MoU expiry alerts (days_left = 25 -> threshold 30 + status expiring_soon)
    first_run = await check_mou_expiries(session, celery_task_id="beat-run-1")
    second_run = await check_mou_expiries(session, celery_task_id="beat-run-2")
    assert first_run == 1
    assert second_run == 0
    assert mou.status == MoUStatus.EXPIRING_SOON.value

    # SLA & Follow-up reminders
    assert await check_enquiry_slas(session, now=now) == 1
    assert await check_enquiry_slas(session, now=now) == 0
    assert await send_follow_up_reminders(session, now=now) == 1
    assert due_followup.status == ActivityStatus.OVERDUE.value

    # Health score: 20 (MoU 50%) + 25 (follow-up <=14d) + 10 (1 recent event) + 15 (rating 5.0) = 70
    refreshed = await refresh_all_college_scores(session, now=now)
    assert refreshed == 1
    assert college.relationship_score == 70

    # Verify Celery tasks & Beat schedule registered
    assert "ccrm.process_roster_import" in celery_app.tasks
    assert "ccrm.check_mou_expiries" in celery_app.tasks
    assert "ccrm.check_enquiry_slas" in celery_app.tasks
    assert "ccrm.send_follow_up_reminders" in celery_app.tasks
    assert "ccrm.refresh_health_scores" in celery_app.tasks
    assert "check-mou-expiries-daily" in celery_app.conf.beat_schedule
