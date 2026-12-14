"""Verification tests for RBAC permissions, User.has_permission, viewer feedback lock, deletes, and region_scope."""

from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.database import get_db
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models.college import College, InstitutionalContact
from app.models.enquiry import Enquiry, FollowUpActivity
from app.models.enums import (
    ActivityStatus,
    ActivityType,
    CollegeStatus,
    CollegeTier,
    CollegeType,
    ContactRole,
    ContactStatus,
    EnquirySource,
    EnquiryStatus,
    EnquiryType,
    EventMode,
    EventStatus,
    EventType,
    MoUStatus,
    MoUType,
    Priority,
    RegistrationStatus,
    UserRole,
)
from app.models.event import Event, Student, StudentEngagement
from app.models.mou import MoU
from app.models.user import User
from tests.test_day2_crm_apis import _InMemoryAsyncSession
from tests.test_day3_events_celery import _Day3AsyncSession


def _user(email: str, role: UserRole, region_scope: str | None = "National", *, is_active: bool = True) -> User:
    now = datetime.now(UTC)
    return User(
        id=uuid4(),
        email=email,
        full_name=email.split("@")[0],
        password_hash=hash_password("StrongPass123!"),
        role=role.value,
        region_scope=region_scope,
        is_active=is_active,
        created_at=now,
        updated_at=now,
    )


def _headers(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(str(user.id), user.role)}"}


def test_user_has_permission_contract() -> None:
    admin = _user("a@ccrm.org", UserRole.ADMIN)
    pm = _user("pm@ccrm.org", UserRole.PARTNERSHIP_MANAGER, "South")
    coord = _user("c@ccrm.org", UserRole.COORDINATOR, "South")
    viewer = _user("v@ccrm.org", UserRole.VIEWER, "National")
    inactive_admin = _user("ia@ccrm.org", UserRole.ADMIN, is_active=False)

    assert admin.has_permission("users:manage") is True
    assert admin.has_permission("audit:read") is True
    assert admin.has_permission("colleges:delete") is True

    assert pm.has_permission("colleges:write") is True
    assert pm.has_permission("contacts:manage_primary") is True
    assert pm.has_permission("enquiries:close") is True
    assert pm.has_permission("mous:write") is True
    assert pm.has_permission("colleges:delete") is False
    assert pm.has_permission("audit:read") is False
    assert pm.has_permission("users:manage") is False

    assert coord.has_permission("events:write") is True
    assert coord.has_permission("engagements:feedback") is True
    assert coord.has_permission("contacts:manage_primary") is False
    assert coord.has_permission("enquiries:close") is False
    assert coord.has_permission("colleges:write") is False
    assert coord.has_permission("mous:write") is False

    assert viewer.has_permission("colleges:read") is True
    assert viewer.has_permission("engagements:feedback") is False
    assert viewer.has_permission("events:write") is False

    assert inactive_admin.has_permission("users:manage") is False


def test_viewer_blocked_from_feedback_and_deletes_restricted_to_admin() -> None:
    now = datetime.now(UTC)
    today = date.today()
    admin = _user("admin@ccrm.org", UserRole.ADMIN, "National")
    pm = _user("pm@ccrm.org", UserRole.PARTNERSHIP_MANAGER, "South")
    coord = _user("coord@ccrm.org", UserRole.COORDINATOR, "South")
    viewer = _user("viewer@ccrm.org", UserRole.VIEWER, "National")

    college = College(
        id=uuid4(),
        name="South Tech",
        code="ST-01",
        college_type=CollegeType.ENGINEERING.value,
        tier=CollegeTier.TIER_1.value,
        status=CollegeStatus.ACTIVE.value,
        city="Chennai",
        state="Tamil Nadu",
        country="India",
        accreditation_meta={},
        relationship_score=80,
        account_owner_id=admin.id,
        created_at=now,
        updated_at=now,
    )
    mou = MoU(
        id=uuid4(),
        college_id=college.id,
        mou_number="MOU-S-1",
        title="South MoU",
        mou_type=MoUType.TRAINING.value,
        status=MoUStatus.ACTIVE.value,
        effective_date=today,
        expiry_date=today + timedelta(days=180),
        auto_renew=False,
        notice_period_days=30,
        terms_metadata={},
        owner_id=pm.id,
        created_at=now,
        updated_at=now,
    )
    event = Event(
        id=uuid4(),
        college_id=college.id,
        title="Cloud Workshop",
        event_type=EventType.WORKSHOP.value,
        mode=EventMode.ON_CAMPUS.value,
        start_at=now + timedelta(days=2),
        end_at=now + timedelta(days=2, hours=3),
        status=EventStatus.REGISTRATION_OPEN.value,
        organizer_id=coord.id,
        feedback_summary={},
        created_at=now,
        updated_at=now,
    )
    student = Student(
        id=uuid4(),
        college_id=college.id,
        roll_number="21CS01",
        full_name="Test Student",
        email="student@southtech.edu",
        created_at=now,
        updated_at=now,
    )
    engagement = StudentEngagement(
        id=uuid4(),
        student_id=student.id,
        event_id=event.id,
        registration_status=RegistrationStatus.ATTENDED.value,
        submission_answers={},
        created_at=now,
    )
    enquiry = Enquiry(
        id=uuid4(),
        college_id=college.id,
        source=EnquirySource.WEBSITE.value,
        enquiry_type=EnquiryType.WORKSHOP_REQUEST.value,
        subject="Workshop Ask",
        description="Needs training",
        status=EnquiryStatus.NEW.value,
        created_at=now,
        updated_at=now,
    )
    activity = FollowUpActivity(
        id=uuid4(),
        college_id=college.id,
        activity_type=ActivityType.CALL.value,
        subject="Follow up",
        status=ActivityStatus.SCHEDULED.value,
        owner_id=coord.id,
        created_at=now,
        updated_at=now,
    )

    session = _Day3AsyncSession([admin, pm, coord, viewer, college, mou, event, student, engagement, enquiry, activity])

    async def _override_db():
        yield session

    app.dependency_overrides[get_db] = _override_db
    client = TestClient(app)
    try:
        # Viewer cannot submit feedback
        fb_viewer = client.post(
            f"/api/v1/engagements/{engagement.id}/feedback",
            headers=_headers(viewer),
            json={"feedback_rating": 5, "feedback_comment": "Should be blocked"},
        )
        assert fb_viewer.status_code == 403

        # Coordinator can submit feedback
        fb_coord = client.post(
            f"/api/v1/engagements/{engagement.id}/feedback",
            headers=_headers(coord),
            json={"feedback_rating": 5, "feedback_comment": "Verified organizer feedback"},
        )
        assert fb_coord.status_code == 200

        # PM blocked from DELETE and audit-logs
        assert client.delete(f"/api/v1/mous/{mou.id}", headers=_headers(pm)).status_code == 403
        assert client.delete(f"/api/v1/events/{event.id}", headers=_headers(pm)).status_code == 403
        assert client.delete(f"/api/v1/students/{student.id}", headers=_headers(pm)).status_code == 403
        assert client.delete(f"/api/v1/enquiries/{enquiry.id}", headers=_headers(pm)).status_code == 403
        assert client.delete(f"/api/v1/activities/{activity.id}", headers=_headers(pm)).status_code == 403
        assert client.get("/api/v1/audit-logs", headers=_headers(pm)).status_code == 403

        # Admin succeeds
        assert client.delete(f"/api/v1/activities/{activity.id}", headers=_headers(admin)).status_code == 204
        assert client.delete(f"/api/v1/enquiries/{enquiry.id}", headers=_headers(admin)).status_code == 204
        assert client.delete(f"/api/v1/mous/{mou.id}", headers=_headers(admin)).status_code == 204
        assert client.get("/api/v1/audit-logs", headers=_headers(admin)).status_code == 200
    finally:
        app.dependency_overrides.clear()


def test_region_scope_isolates_colleges_mous_and_enquiries() -> None:
    now = datetime.now(UTC)
    today = date.today()
    admin = _user("admin@ccrm.org", UserRole.ADMIN, "National")
    pm_south = _user("pm.south@ccrm.org", UserRole.PARTNERSHIP_MANAGER, "South")
    pm_north = _user("pm.north@ccrm.org", UserRole.PARTNERSHIP_MANAGER, "North")
    viewer_national = _user("viewer@ccrm.org", UserRole.VIEWER, "National")

    south_college = College(
        id=uuid4(),
        name="Chennai Engineering",
        code="CHN-01",
        college_type=CollegeType.ENGINEERING.value,
        tier=CollegeTier.TIER_1.value,
        status=CollegeStatus.ACTIVE.value,
        city="Chennai",
        state="Tamil Nadu",
        country="India",
        accreditation_meta={},
        relationship_score=75,
        account_owner_id=pm_south.id,
        created_at=now,
        updated_at=now,
    )
    north_college = College(
        id=uuid4(),
        name="Delhi Institute",
        code="DEL-01",
        college_type=CollegeType.ENGINEERING.value,
        tier=CollegeTier.TIER_1.value,
        status=CollegeStatus.ACTIVE.value,
        city="New Delhi",
        state="Delhi",
        country="India",
        accreditation_meta={},
        relationship_score=70,
        account_owner_id=pm_north.id,
        created_at=now,
        updated_at=now,
    )
    north_mou = MoU(
        id=uuid4(),
        college_id=north_college.id,
        mou_number="MOU-N-1",
        title="North MoU",
        mou_type=MoUType.PLACEMENT.value,
        status=MoUStatus.ACTIVE.value,
        effective_date=today,
        expiry_date=today + timedelta(days=90),
        auto_renew=False,
        notice_period_days=30,
        terms_metadata={},
        owner_id=pm_north.id,
        created_at=now,
        updated_at=now,
    )

    session = _Day3AsyncSession([admin, pm_south, pm_north, viewer_national, south_college, north_college, north_mou])

    async def _override_db():
        yield session

    app.dependency_overrides[get_db] = _override_db
    client = TestClient(app)
    try:
        # South PM sees only South college; North PM sees only North; National Viewer sees both
        south_list = client.get("/api/v1/colleges", headers=_headers(pm_south))
        assert south_list.status_code == 200
        assert [c["code"] for c in south_list.json()["items"]] == ["CHN-01"]

        north_list = client.get("/api/v1/colleges", headers=_headers(pm_north))
        assert north_list.status_code == 200
        assert [c["code"] for c in north_list.json()["items"]] == ["DEL-01"]

        national_list = client.get("/api/v1/colleges", headers=_headers(viewer_national))
        assert national_list.status_code == 200
        assert national_list.json()["total"] == 2

        # Cross-region detail and write rejected with 403
        assert client.get(f"/api/v1/colleges/{north_college.id}", headers=_headers(pm_south)).status_code == 403
        assert client.get(f"/api/v1/mous/{north_mou.id}", headers=_headers(pm_south)).status_code == 403
        assert (
            client.post(
                "/api/v1/colleges",
                headers=_headers(pm_south),
                json={
                    "name": "Unauthorized North College",
                    "code": "NORTH-99",
                    "college_type": "engineering",
                    "city": "Jaipur",
                    "state": "Rajasthan",
                    "country": "India",
                },
            ).status_code
            == 403
        )

        # Admin can always access cross-region records
        assert client.get(f"/api/v1/mous/{north_mou.id}", headers=_headers(admin)).status_code == 200
    finally:
        app.dependency_overrides.clear()


def test_coordinator_blocked_from_closing_enquiry_and_primary_contact_governance() -> None:
    now = datetime.now(UTC)
    pm = _user("pm@ccrm.org", UserRole.PARTNERSHIP_MANAGER, "South")
    coord = _user("coord@ccrm.org", UserRole.COORDINATOR, "South")

    college = College(
        id=uuid4(),
        name="South College",
        code="SC-01",
        college_type=CollegeType.ENGINEERING.value,
        tier=CollegeTier.TIER_1.value,
        status=CollegeStatus.ACTIVE.value,
        city="Chennai",
        state="Tamil Nadu",
        country="India",
        accreditation_meta={},
        relationship_score=80,
        account_owner_id=pm.id,
        created_at=now,
        updated_at=now,
    )
    contact = InstitutionalContact(
        id=uuid4(),
        college_id=college.id,
        full_name="Prof. Rao",
        designation="TPO",
        role_category=ContactRole.TPO.value,
        email="rao@south.edu",
        is_primary=False,
        communication_prefs={},
        status=ContactStatus.ACTIVE.value,
        created_at=now,
        updated_at=now,
    )
    enquiry = Enquiry(
        id=uuid4(),
        college_id=college.id,
        source=EnquirySource.WEBSITE.value,
        enquiry_type=EnquiryType.MOU_INQUIRY.value,
        subject="Partnership Lead",
        description="Needs manager evaluation",
        status=EnquiryStatus.QUALIFIED.value,
        priority=Priority.MEDIUM.value,
        custom_fields={},
        version=1,
        created_at=now,
        updated_at=now,
    )

    session = _InMemoryAsyncSession([pm, coord, college, contact, enquiry])

    async def _override_db():
        yield session

    app.dependency_overrides[get_db] = _override_db
    client = TestClient(app)
    try:
        # Coordinator cannot mark enquiry lost or promote/archive primary contact
        assert (
            client.patch(
                f"/api/v1/enquiries/{enquiry.id}",
                headers=_headers(coord),
                json={"version": 1, "status": "lost"},
            ).status_code
            == 403
        )
        assert (
            client.patch(
                f"/api/v1/contacts/{contact.id}",
                headers=_headers(coord),
                json={"is_primary": True},
            ).status_code
            == 403
        )
        assert (
            client.patch(
                f"/api/v1/contacts/{contact.id}",
                headers=_headers(coord),
                json={"status": "left_institution"},
            ).status_code
            == 403
        )

        # Partnership Manager succeeds on both
        assert (
            client.patch(
                f"/api/v1/contacts/{contact.id}",
                headers=_headers(pm),
                json={"is_primary": True},
            ).status_code
            == 200
        )
        assert (
            client.patch(
                f"/api/v1/enquiries/{enquiry.id}",
                headers=_headers(pm),
                json={"version": 1, "status": "lost"},
            ).status_code
            == 200
        )
    finally:
        app.dependency_overrides.clear()
