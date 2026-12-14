"""Comprehensive Day 2 tests for Colleges, Contacts, MoUs, Enquiries, Activities, and Audit APIs."""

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

from app.core.database import get_db
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models.college import College, Department, InstitutionalContact
from app.models.enquiry import Enquiry, FollowUpActivity
from app.models.enums import UserRole
from app.models.event import Event
from app.models.mou import MoU, MoUDeliverable
from app.models.user import AuditLog, User


class _ResultStub:
    def __init__(self, rows: list[Any], count_val: int | None = None) -> None:
        self._rows = rows
        self._count_val = count_val

    def scalar_one_or_none(self) -> Any:
        return self._rows[0] if self._rows else None

    def scalar_one(self) -> Any:
        if self._count_val is not None:
            return self._count_val
        return self._rows[0] if self._rows else None

    def scalars(self) -> "_ResultStub":
        return self

    def all(self) -> list[Any]:
        return self._rows


class _InMemoryAsyncSession:
    """In-memory async session evaluating SQLAlchemy expressions across all Day 2 models."""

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
        if hasattr(obj, "is_primary") and getattr(obj, "is_primary", None) is None:
            obj.is_primary = False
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

    async def execute(self, stmt: Any) -> _ResultStub:
        desc = stmt.column_descriptions[0]
        is_count = desc["entity"] is None and "count" in str(desc["expr"]).lower()
        target_cls = desc["entity"] or stmt.get_final_froms()[0].entity_namespace
        rows = list(self.store.get(target_cls, []))

        for criterion in getattr(stmt, "_where_criteria", ()):
            rows = [r for r in rows if self._eval_expr(r, criterion)]

        if is_count:
            return _ResultStub([], count_val=len(rows))

        limit = getattr(stmt, "_limit_clause", None)
        offset = getattr(stmt, "_offset_clause", None)
        off_val = offset.value if offset is not None else 0
        lim_val = limit.value if limit is not None else len(rows)
        return _ResultStub(rows[off_val : off_val + lim_val])

    def _resolve_val(self, row: Any, expr: Any) -> Any:
        if isinstance(expr, Null):
            return None
        if isinstance(expr, True_):
            return True
        if isinstance(expr, False_):
            return False
        if isinstance(expr, (Grouping, Cast)):
            return self._resolve_val(row, expr.element if hasattr(expr, "element") else expr.clause)
        if hasattr(expr, "value"):
            return expr.value
        key = getattr(expr, "key", None)
        if isinstance(key, str) and hasattr(row, key):
            return getattr(row, key)
        # Handle JSONB subscript / .astext: accreditation_meta['naac_grade'].astext
        if hasattr(expr, "left") and hasattr(expr, "right"):
            op_obj = getattr(expr, "operator", None)
            if op_obj == operators.json_getitem_op or getattr(op_obj, "opstring", None) in ("->", "->>"):
                base = self._resolve_val(row, expr.left)
                json_key = self._resolve_val(row, expr.right)
                return base.get(json_key) if isinstance(base, dict) else None
        if hasattr(expr, "element"):
            return self._resolve_val(row, expr.element)
        return None

    def _eval_expr(self, row: Any, expr: Any) -> bool:
        if isinstance(expr, Grouping):
            return self._eval_expr(row, expr.element)
        if isinstance(expr, BooleanClauseList):
            results = [self._eval_expr(row, c) for c in expr.clauses]
            return any(results) if expr.operator == operators.or_ else all(results)
        if isinstance(expr, BinaryExpression):
            op = expr.operator
            left = self._resolve_val(row, expr.left)
            if op == operators.is_:
                return left is self._resolve_val(row, expr.right)
            if op == operators.is_not:
                return left is not self._resolve_val(row, expr.right)
            if op == operators.eq:
                return str(left) == str(self._resolve_val(row, expr.right)) if left is not None else False
            if op == operators.ne:
                return str(left) != str(self._resolve_val(row, expr.right))
            if op == operators.lt:
                return left is not None and left < self._resolve_val(row, expr.right)
            if op == operators.le:
                return left is not None and left <= self._resolve_val(row, expr.right)
            if op == operators.in_op:
                rhs = self._resolve_val(row, expr.right) or []
                return left in rhs
            if op == operators.not_in_op:
                rhs = self._resolve_val(row, expr.right) or []
                return left not in rhs
            if op == operators.ilike_op:
                rhs = str(self._resolve_val(row, expr.right) or "").strip("%").lower()
                return left is not None and rhs in str(left).lower()
        return True


def _make_admin() -> User:
    now = datetime.now(UTC)
    return User(
        id=uuid4(),
        email="admin@ccrm.org",
        full_name="System Admin",
        password_hash=hash_password("Pass1234!"),
        role=UserRole.ADMIN.value,
        region_scope="National",
        is_active=True,
        created_at=now,
        updated_at=now,
    )


def _seed_users() -> tuple[User, User, User]:
    now = datetime.now(UTC)
    manager = User(
        id=uuid4(),
        email="pm@ccrm.org",
        full_name="Partnership Manager",
        password_hash=hash_password("Pass1234!"),
        role=UserRole.PARTNERSHIP_MANAGER.value,
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    coord = User(
        id=uuid4(),
        email="coord@ccrm.org",
        full_name="Event Coordinator",
        password_hash=hash_password("Pass1234!"),
        role=UserRole.COORDINATOR.value,
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    viewer = User(
        id=uuid4(),
        email="viewer@ccrm.org",
        full_name="Read Only Viewer",
        password_hash=hash_password("Pass1234!"),
        role=UserRole.VIEWER.value,
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    return manager, coord, viewer


def _client_with_store(session: _InMemoryAsyncSession) -> TestClient:
    async def _override_db():
        yield session

    app.dependency_overrides[get_db] = _override_db
    return TestClient(app)


def test_colleges_departments_and_contacts_lifecycle() -> None:
    admin = _make_admin()
    manager, coord, viewer = _seed_users()
    session = _InMemoryAsyncSession([admin, manager, coord, viewer])
    client = _client_with_store(session)
    try:
        admin_headers = {"Authorization": f"Bearer {create_access_token(str(admin.id), admin.role)}"}
        pm_headers = {"Authorization": f"Bearer {create_access_token(str(manager.id), manager.role)}"}
        viewer_headers = {"Authorization": f"Bearer {create_access_token(str(viewer.id), viewer.role)}"}
        coord_headers = {"Authorization": f"Bearer {create_access_token(str(coord.id), coord.role)}"}

        # Viewer cannot create college
        assert (
            client.post(
                "/api/v1/colleges",
                headers=viewer_headers,
                json={
                    "name": "Alpha College",
                    "code": "ALPHA-01",
                    "college_type": "engineering",
                    "city": "Pune",
                    "state": "Maharashtra",
                    "country": "India",
                },
            ).status_code
            == 403
        )

        # Manager creates college
        c_resp = client.post(
            "/api/v1/colleges",
            headers=pm_headers,
            json={
                "name": "Alpha Institute of Technology",
                "code": "ALPHA-01",
                "college_type": "engineering",
                "tier": "tier_1",
                "status": "active",
                "city": "Chennai",
                "state": "Tamil Nadu",
                "country": "India",
                "accreditation_meta": {"naac_grade": "A+", "autonomous": True},
            },
        )
        assert c_resp.status_code == 201
        college_id = c_resp.json()["id"]

        # Duplicate college code rejected
        dup_college = client.post(
            "/api/v1/colleges",
            headers=pm_headers,
            json={
                "name": "Duplicate",
                "code": "ALPHA-01",
                "college_type": "engineering",
                "city": "Chennai",
                "state": "Tamil Nadu",
                "country": "India",
            },
        )
        assert dup_college.status_code == 409

        # Filter by JSONB naac_grade and search query
        listed = client.get("/api/v1/colleges?naac_grade=A%2B&q=alpha", headers=viewer_headers)
        assert listed.status_code == 200
        assert listed.json()["total"] == 1

        # Add department + duplicate department check
        d_resp = client.post(
            f"/api/v1/colleges/{college_id}/departments",
            headers=coord_headers,
            json={"name": "Computer Science", "student_strength": 180},
        )
        assert d_resp.status_code == 201
        assert (
            client.post(
                f"/api/v1/colleges/{college_id}/departments",
                headers=coord_headers,
                json={"name": "Computer Science", "student_strength": 200},
            ).status_code
            == 409
        )

        # Primary contact enforcement: adding second primary demotes first
        p1 = client.post(
            f"/api/v1/colleges/{college_id}/contacts",
            headers=coord_headers,
            json={
                "full_name": "Dr. Meera",
                "designation": "TPO",
                "role_category": "tpo",
                "email": "tpo@alpha.edu",
                "is_primary": True,
            },
        )
        assert p1.status_code == 201
        p2 = client.post(
            f"/api/v1/colleges/{college_id}/contacts",
            headers=coord_headers,
            json={
                "full_name": "Prof. Arun",
                "designation": "Dean",
                "role_category": "decision_maker",
                "email": "dean@alpha.edu",
                "is_primary": True,
            },
        )
        assert p2.status_code == 201

        contacts = client.get(f"/api/v1/colleges/{college_id}/contacts", headers=viewer_headers).json()["items"]
        primaries = [c for c in contacts if c["is_primary"]]
        assert len(primaries) == 1
        assert primaries[0]["email"] == "dean@alpha.edu"

        # Soft delete college is admin-only; hides it from get
        assert client.delete(f"/api/v1/colleges/{college_id}", headers=pm_headers).status_code == 403
        assert client.delete(f"/api/v1/colleges/{college_id}", headers=admin_headers).status_code == 204
        assert client.get(f"/api/v1/colleges/{college_id}", headers=viewer_headers).status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_mou_state_machine_optimistic_lock_renewal_and_deliverables() -> None:
    manager, coord, _viewer = _seed_users()
    session = _InMemoryAsyncSession([manager, coord])
    client = _client_with_store(session)
    try:
        pm_headers = {"Authorization": f"Bearer {create_access_token(str(manager.id), manager.role)}"}
        coord_headers = {"Authorization": f"Bearer {create_access_token(str(coord.id), coord.role)}"}

        college_id = client.post(
            "/api/v1/colleges",
            headers=pm_headers,
            json={
                "name": "Beta Engineering",
                "code": "BETA-01",
                "college_type": "engineering",
                "city": "Bengaluru",
                "state": "Karnataka",
                "country": "India",
            },
        ).json()["id"]

        today = date.today()
        mou_resp = client.post(
            "/api/v1/mous",
            headers=pm_headers,
            json={
                "college_id": college_id,
                "mou_number": "CCRM-MOU-2026-100",
                "title": "AI Skilling Partnership",
                "mou_type": "training",
                "status": "draft",
                "effective_date": today.isoformat(),
                "expiry_date": (today + timedelta(days=365)).isoformat(),
                "deliverables": [
                    {"title": "Cloud Workshops", "deliverable_type": "workshop", "target_count": 2}
                ],
            },
        )
        assert mou_resp.status_code == 201
        mou_data = mou_resp.json()
        mou_id = mou_data["id"]
        deliverable_id = mou_data["deliverables"][0]["id"]

        # Invalid transition draft -> renewed blocked
        bad_transition = client.patch(
            f"/api/v1/mous/{mou_id}",
            headers=pm_headers,
            json={"version": 1, "status": "renewed"},
        )
        assert bad_transition.status_code == 422

        # Valid transition draft -> active bumps version to 2
        activated = client.patch(
            f"/api/v1/mous/{mou_id}",
            headers=pm_headers,
            json={"version": 1, "status": "active"},
        )
        assert activated.status_code == 200
        assert activated.json()["version"] == 2

        # Stale version 1 triggers 409 Conflict
        stale = client.patch(
            f"/api/v1/mous/{mou_id}",
            headers=pm_headers,
            json={"version": 1, "title": "Stale Edit"},
        )
        assert stale.status_code == 409

        # Deliverable progress transitions pending -> in_progress -> fulfilled
        p1 = client.patch(
            f"/api/v1/mous/deliverables/{deliverable_id}",
            headers=coord_headers,
            json={"increment_by": 1},
        )
        assert p1.status_code == 200
        assert p1.json()["status"] == "in_progress"
        p2 = client.patch(
            f"/api/v1/mous/deliverables/{deliverable_id}",
            headers=coord_headers,
            json={"increment_by": 1},
        )
        assert p2.status_code == 200
        assert p2.json()["status"] == "fulfilled"

        # Renew MoU creates linked child MoU and marks parent renewed
        renewed = client.post(
            f"/api/v1/mous/{mou_id}/renew",
            headers=pm_headers,
            json={
                "version": 2,
                "new_mou_number": "CCRM-MOU-2027-100",
                "effective_date": (today + timedelta(days=366)).isoformat(),
                "expiry_date": (today + timedelta(days=730)).isoformat(),
            },
        )
        assert renewed.status_code == 201
        assert renewed.json()["parent_mou_id"] == mou_id
        parent_after = client.get(f"/api/v1/mous/{mou_id}", headers=pm_headers).json()
        assert parent_after["status"] == "renewed"
    finally:
        app.dependency_overrides.clear()


def test_enquiries_conversions_activities_and_audit_logs() -> None:
    admin = _make_admin()
    manager, coord, _viewer = _seed_users()
    session = _InMemoryAsyncSession([admin, manager, coord])
    client = _client_with_store(session)
    try:
        admin_headers = {"Authorization": f"Bearer {create_access_token(str(admin.id), admin.role)}"}
        pm_headers = {"Authorization": f"Bearer {create_access_token(str(manager.id), manager.role)}"}
        coord_headers = {"Authorization": f"Bearer {create_access_token(str(coord.id), coord.role)}"}

        college_id = client.post(
            "/api/v1/colleges",
            headers=pm_headers,
            json={
                "name": "Gamma University",
                "code": "GAMMA-01",
                "college_type": "university",
                "city": "Hyderabad",
                "state": "Telangana",
                "country": "India",
            },
        ).json()["id"]

        # Create 2 enquiries: one converts to MoU, one converts to Event
        e1 = client.post(
            "/api/v1/enquiries",
            headers=coord_headers,
            json={
                "college_id": college_id,
                "source": "website",
                "enquiry_type": "mou_inquiry",
                "subject": "3-Year Placement MoU Inquiry",
                "description": "Interested in annual training and hiring drives.",
                "priority": "high",
            },
        )
        assert e1.status_code == 201
        e1_id = e1.json()["id"]

        # Update with stale version -> 409
        assert (
            client.patch(
                f"/api/v1/enquiries/{e1_id}",
                headers=coord_headers,
                json={"version": 99, "status": "qualified"},
            ).status_code
            == 409
        )

        today = date.today()
        conv_mou = client.post(
            f"/api/v1/enquiries/{e1_id}/convert-to-mou",
            headers=pm_headers,
            json={
                "version": 1,
                "mou_number": "CCRM-MOU-2026-200",
                "effective_date": today.isoformat(),
                "expiry_date": (today + timedelta(days=365)).isoformat(),
            },
        )
        assert conv_mou.status_code == 200
        assert conv_mou.json()["status"] == "converted"
        assert conv_mou.json()["converted_mou_id"] is not None

        # Second conversion blocked
        assert (
            client.post(
                f"/api/v1/enquiries/{e1_id}/convert-to-mou",
                headers=pm_headers,
                json={
                    "version": 2,
                    "mou_number": "CCRM-MOU-2026-201",
                    "effective_date": today.isoformat(),
                    "expiry_date": (today + timedelta(days=365)).isoformat(),
                },
            ).status_code
            == 409
        )

        # Second enquiry converts to Event
        e2_id = client.post(
            "/api/v1/enquiries",
            headers=coord_headers,
            json={
                "college_id": college_id,
                "source": "referral",
                "enquiry_type": "workshop_request",
                "subject": "FastAPI & React Bootcamp",
                "description": "2-day hands-on campus workshop.",
            },
        ).json()["id"]

        start = datetime.now(UTC) + timedelta(days=10)
        conv_evt = client.post(
            f"/api/v1/enquiries/{e2_id}/convert-to-event",
            headers=coord_headers,
            json={
                "version": 1,
                "event_type": "workshop",
                "mode": "on_campus",
                "start_at": start.isoformat(),
                "end_at": (start + timedelta(hours=6)).isoformat(),
                "capacity": 120,
            },
        )
        assert conv_evt.status_code == 200
        assert conv_evt.json()["status"] == "converted"
        assert conv_evt.json()["converted_event_id"] is not None

        # Follow-up activity create + complete
        act = client.post(
            "/api/v1/activities",
            headers=coord_headers,
            json={
                "college_id": college_id,
                "enquiry_id": e2_id,
                "activity_type": "call",
                "subject": "Confirm auditorium and projector setup",
            },
        )
        assert act.status_code == 201
        act_id = act.json()["id"]

        completed = client.patch(
            f"/api/v1/activities/{act_id}/complete",
            headers=coord_headers,
            json={
                "outcome": "positive",
                "notes": "Confirmed 120-seat seminar hall.",
                "next_follow_up_at": (datetime.now(UTC) + timedelta(days=3)).isoformat(),
            },
        )
        assert completed.status_code == 200
        assert completed.json()["status"] == "completed"
        assert completed.json()["outcome"] == "positive"

        # Soft-delete enquiry & follow-up activity (admin only)
        assert client.delete(f"/api/v1/enquiries/{e1_id}", headers=pm_headers).status_code == 403
        assert client.delete(f"/api/v1/activities/{act_id}", headers=pm_headers).status_code == 403
        assert client.delete(f"/api/v1/enquiries/{e1_id}", headers=admin_headers).status_code == 204
        assert client.delete(f"/api/v1/activities/{act_id}", headers=admin_headers).status_code == 204
        assert client.get(f"/api/v1/enquiries/{e1_id}", headers=admin_headers).status_code == 404

        # Audit logs recorded across operations (admin only)
        assert client.get("/api/v1/audit-logs", headers=pm_headers).status_code == 403
        audits = client.get("/api/v1/audit-logs", headers=admin_headers)
        assert audits.status_code == 200
        assert audits.json()["total"] >= 8
    finally:
        app.dependency_overrides.clear()
