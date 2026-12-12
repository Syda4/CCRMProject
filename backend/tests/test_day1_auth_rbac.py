"""Functional tests for Day 1 health, authentication, RBAC, and user management."""

from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.database import get_db
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models.enums import UserRole
from app.models.user import AuditLog, User


class _FakeResult:
    def __init__(self, rows: list[User]) -> None:
        self._rows = rows

    def scalar_one_or_none(self) -> User | None:
        return self._rows[0] if self._rows else None

    def scalar_one(self) -> int:
        return len(self._rows)

    def scalars(self) -> "_FakeResult":
        return self

    def all(self) -> list[User]:
        return self._rows


class _FakeAsyncSession:
    """In-memory async session stub for testing Day 1 API handlers deterministically."""

    def __init__(self, users: list[User]) -> None:
        self.users = users
        self.audit_logs: list[AuditLog] = []
        self.db_ok = True

    def add(self, obj: object) -> None:
        if isinstance(obj, User):
            now = datetime.now(UTC)
            if getattr(obj, "id", None) is None:
                obj.id = uuid4()
            if getattr(obj, "created_at", None) is None:
                obj.created_at = now
            if getattr(obj, "updated_at", None) is None:
                obj.updated_at = now
            if getattr(obj, "is_active", None) is None:
                obj.is_active = True
            self.users.append(obj)
        elif isinstance(obj, AuditLog):
            self.audit_logs.append(obj)

    async def flush(self) -> None:
        return None

    async def commit(self) -> None:
        return None

    async def refresh(self, obj: object) -> None:
        if isinstance(obj, User):
            obj.updated_at = datetime.now(UTC)

    async def execute(self, stmt: object) -> _FakeResult:
        sql = str(stmt)
        if sql.strip() == "SELECT 1":
            if not self.db_ok:
                raise RuntimeError("DB down")
            return _FakeResult([])

        params = stmt.compile().params  # type: ignore[attr-defined]
        if "count(" in sql.lower():
            filtered = self._filter_users(params)
            return _FakeResult(filtered)
        filtered = self._filter_users(params)
        return _FakeResult(filtered)

    def _filter_users(self, params: dict[str, object]) -> list[User]:
        rows = list(self.users)
        for key, value in params.items():
            if key.startswith("email"):
                rows = [u for u in rows if u.email == value]
            elif key.startswith("id"):
                rows = [u for u in rows if str(u.id) == str(value)]
            elif key.startswith("role"):
                rows = [u for u in rows if u.role == value]
            elif key.startswith("is_active"):
                rows = [u for u in rows if u.is_active == value]
        return rows


def _make_user(*, email: str, role: UserRole, active: bool = True) -> User:
    now = datetime.now(UTC)
    return User(
        id=uuid4(),
        email=email,
        full_name=f"{role.value.title()} User",
        password_hash=hash_password("StrongPass123!"),
        role=role.value,
        region_scope="South",
        is_active=active,
        created_at=now,
        updated_at=now,
    )


def _with_fake_db(session: _FakeAsyncSession) -> TestClient:
    async def _override_db():
        yield session

    app.dependency_overrides[get_db] = _override_db
    return TestClient(app)


def test_health_ok_and_degraded(monkeypatch) -> None:
    session = _FakeAsyncSession([])
    client = _with_fake_db(session)
    try:
        async def _redis_up() -> bool:
            return True

        monkeypatch.setattr("app.main.ping_redis", _redis_up)
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"
        assert resp.json()["database"] == "ok"
        assert resp.json()["redis"] == "ok"

        async def _redis_down() -> bool:
            return False

        monkeypatch.setattr("app.main.ping_redis", _redis_down)
        resp2 = client.get("/health")
        assert resp2.status_code == 200
        assert resp2.json()["status"] == "degraded"
        assert resp2.json()["redis"] == "error"
    finally:
        app.dependency_overrides.clear()


def test_login_and_me_flow() -> None:
    admin = _make_user(email="admin@ccrm.org", role=UserRole.ADMIN)
    inactive = _make_user(email="disabled@ccrm.org", role=UserRole.VIEWER, active=False)
    session = _FakeAsyncSession([admin, inactive])
    client = _with_fake_db(session)
    try:
        ok = client.post(
            "/api/v1/auth/login",
            data={"username": "admin@ccrm.org", "password": "StrongPass123!"},
        )
        assert ok.status_code == 200
        token = ok.json()["access_token"]

        me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert me.status_code == 200
        assert me.json()["email"] == "admin@ccrm.org"
        assert me.json()["role"] == "admin"

        bad_pw = client.post(
            "/api/v1/auth/login",
            data={"username": "admin@ccrm.org", "password": "WrongPassword"},
        )
        assert bad_pw.status_code == 401

        disabled = client.post(
            "/api/v1/auth/login",
            data={"username": "disabled@ccrm.org", "password": "StrongPass123!"},
        )
        assert disabled.status_code == 403
    finally:
        app.dependency_overrides.clear()


def test_rbac_user_registration_listing_and_update() -> None:
    admin = _make_user(email="admin@ccrm.org", role=UserRole.ADMIN)
    coord = _make_user(email="coord@ccrm.org", role=UserRole.COORDINATOR)
    session = _FakeAsyncSession([admin, coord])
    client = _with_fake_db(session)
    try:
        admin_token = create_access_token(subject=str(admin.id), role=admin.role)
        coord_token = create_access_token(subject=str(coord.id), role=coord.role)

        # Coordinator cannot register users
        forbidden = client.post(
            "/api/v1/auth/register",
            headers={"Authorization": f"Bearer {coord_token}"},
            json={
                "email": "new@ccrm.org",
                "full_name": "New Manager",
                "password": "Password123!",
                "role": "partnership_manager",
            },
        )
        assert forbidden.status_code == 403

        # Admin registers user + writes audit log
        created = client.post(
            "/api/v1/auth/register",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={
                "email": "manager@ccrm.org",
                "full_name": "Partnership Lead",
                "password": "Password123!",
                "role": "partnership_manager",
                "region_scope": "West",
            },
        )
        assert created.status_code == 201
        created_id = created.json()["id"]
        assert len(session.audit_logs) == 1
        assert session.audit_logs[0].action == "CREATE"

        # Duplicate email rejected
        dup = client.post(
            "/api/v1/auth/register",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={
                "email": "manager@ccrm.org",
                "full_name": "Duplicate",
                "password": "Password123!",
                "role": "viewer",
            },
        )
        assert dup.status_code == 409

        # Admin lists users; coordinator cannot
        assert client.get("/api/v1/users", headers={"Authorization": f"Bearer {coord_token}"}).status_code == 403
        listing = client.get("/api/v1/users", headers={"Authorization": f"Bearer {admin_token}"})
        assert listing.status_code == 200
        assert listing.json()["total"] == 3

        # Admin updates user role + writes audit diff
        updated = client.patch(
            f"/api/v1/users/{created_id}",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={"role": "admin", "is_active": False},
        )
        assert updated.status_code == 200
        assert updated.json()["role"] == "admin"
        assert updated.json()["is_active"] is False
        assert len(session.audit_logs) == 2
        assert session.audit_logs[1].action == "UPDATE"
        assert session.audit_logs[1].diff_payload["after"] == {"role": "admin", "is_active": False}
    finally:
        app.dependency_overrides.clear()
