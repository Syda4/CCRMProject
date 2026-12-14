"""Idempotent seed script populating all CCRM roles, colleges, MoUs, enquiries, events, students, and alerts."""

import asyncio
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.core.security import hash_password
from app.models.college import College, Department, InstitutionalContact
from app.models.enquiry import Enquiry, FollowUpActivity
from app.models.enums import (
    ActivityOutcome,
    ActivityStatus,
    ActivityType,
    AuditAction,
    CollegeStatus,
    CollegeTier,
    CollegeType,
    ContactRole,
    DeliverableStatus,
    DeliverableType,
    EnquirySource,
    EnquiryStatus,
    EnquiryType,
    EventMode,
    EventStatus,
    EventType,
    JobStatus,
    MoUStatus,
    MoUType,
    NotificationCategory,
    Priority,
    RegistrationStatus,
    UserRole,
)
from app.models.event import Event, EventSession, Student, StudentEngagement
from app.models.mou import MoU, MoUDeliverable
from app.models.operations import Notification, RosterImportJob
from app.models.user import AuditLog, User

SEED_USERS = [
    ("admin@ccrm.org", "CCRM Admin", "ChangeMe123!", UserRole.ADMIN, "National"),
    ("pm@ccrm.org", "Priya Manager", "ManagerPass123!", UserRole.PARTNERSHIP_MANAGER, "South"),
    ("coord@ccrm.org", "Karthik Coordinator", "CoordPass123!", UserRole.COORDINATOR, "South"),
    ("viewer@ccrm.org", "Ananya Viewer", "ViewerPass123!", UserRole.VIEWER, "National"),
]


async def _get_or_create_college(session: AsyncSession, code: str, **defaults: Any) -> College:
    existing = (
        await session.execute(select(College).where(College.code == code, College.deleted_at.is_(None)))
    ).scalars().first()
    if existing is not None:
        return existing
    obj = College(code=code, **defaults)
    session.add(obj)
    await session.flush()
    return obj


async def _get_or_create_department(
    session: AsyncSession, college_id: UUID, name: str, **defaults: Any
) -> Department:
    existing = (
        await session.execute(
            select(Department).where(Department.college_id == college_id, Department.name == name)
        )
    ).scalars().first()
    if existing is not None:
        return existing
    obj = Department(college_id=college_id, name=name, **defaults)
    session.add(obj)
    await session.flush()
    return obj


async def _get_or_create_contact(
    session: AsyncSession, college_id: UUID, email: str, **defaults: Any
) -> InstitutionalContact:
    existing = (
        await session.execute(
            select(InstitutionalContact).where(
                InstitutionalContact.college_id == college_id,
                InstitutionalContact.email == email,
                InstitutionalContact.deleted_at.is_(None),
            )
        )
    ).scalars().first()
    if existing is not None:
        return existing
    payload = dict(defaults)
    if payload.get("is_primary"):
        active_primary = (
            await session.execute(
                select(InstitutionalContact).where(
                    InstitutionalContact.college_id == college_id,
                    InstitutionalContact.is_primary.is_(True),
                    InstitutionalContact.deleted_at.is_(None),
                )
            )
        ).scalars().first()
        if active_primary is not None:
            payload["is_primary"] = False
    obj = InstitutionalContact(college_id=college_id, email=email, **payload)
    session.add(obj)
    await session.flush()
    return obj


async def _get_or_create_mou(session: AsyncSession, mou_number: str, **defaults: Any) -> MoU:
    existing = (
        await session.execute(select(MoU).where(MoU.mou_number == mou_number, MoU.deleted_at.is_(None)))
    ).scalars().first()
    if existing is not None:
        return existing
    obj = MoU(mou_number=mou_number, **defaults)
    session.add(obj)
    await session.flush()
    return obj


async def _get_or_create_deliverable(
    session: AsyncSession, mou_id: UUID, title: str, **defaults: Any
) -> MoUDeliverable:
    existing = (
        await session.execute(
            select(MoUDeliverable).where(MoUDeliverable.mou_id == mou_id, MoUDeliverable.title == title)
        )
    ).scalars().first()
    if existing is not None:
        return existing
    obj = MoUDeliverable(mou_id=mou_id, title=title, **defaults)
    session.add(obj)
    await session.flush()
    return obj


async def _get_or_create_enquiry(
    session: AsyncSession, college_id: UUID | None, subject: str, **defaults: Any
) -> Enquiry:
    existing = (
        await session.execute(
            select(Enquiry).where(
                Enquiry.college_id == college_id,
                Enquiry.subject == subject,
                Enquiry.deleted_at.is_(None),
            )
        )
    ).scalars().first()
    if existing is not None:
        return existing
    obj = Enquiry(college_id=college_id, subject=subject, **defaults)
    session.add(obj)
    await session.flush()
    return obj


async def _get_or_create_activity(
    session: AsyncSession, college_id: UUID, subject: str, **defaults: Any
) -> FollowUpActivity:
    existing = (
        await session.execute(
            select(FollowUpActivity).where(
                FollowUpActivity.college_id == college_id,
                FollowUpActivity.subject == subject,
                FollowUpActivity.deleted_at.is_(None),
            )
        )
    ).scalars().first()
    if existing is not None:
        return existing
    obj = FollowUpActivity(college_id=college_id, subject=subject, **defaults)
    session.add(obj)
    await session.flush()
    return obj


async def _get_or_create_event(
    session: AsyncSession, college_id: UUID, title: str, **defaults: Any
) -> Event:
    existing = (
        await session.execute(
            select(Event).where(Event.college_id == college_id, Event.title == title, Event.deleted_at.is_(None))
        )
    ).scalars().first()
    if existing is not None:
        return existing
    obj = Event(college_id=college_id, title=title, **defaults)
    session.add(obj)
    await session.flush()
    return obj


async def _get_or_create_session(
    session: AsyncSession, event_id: UUID, title: str, **defaults: Any
) -> EventSession:
    existing = (
        await session.execute(
            select(EventSession).where(EventSession.event_id == event_id, EventSession.title == title)
        )
    ).scalars().first()
    if existing is not None:
        return existing
    obj = EventSession(event_id=event_id, title=title, **defaults)
    session.add(obj)
    await session.flush()
    return obj


async def _get_or_create_student(
    session: AsyncSession, college_id: UUID, roll_number: str, **defaults: Any
) -> Student:
    existing = (
        await session.execute(
            select(Student).where(
                Student.college_id == college_id,
                Student.roll_number == roll_number,
                Student.deleted_at.is_(None),
            )
        )
    ).scalars().first()
    if existing is not None:
        return existing
    obj = Student(college_id=college_id, roll_number=roll_number, **defaults)
    session.add(obj)
    await session.flush()
    return obj


async def _get_or_create_engagement(
    session: AsyncSession, student_id: UUID, event_id: UUID, **defaults: Any
) -> StudentEngagement:
    existing = (
        await session.execute(
            select(StudentEngagement).where(
                StudentEngagement.student_id == student_id,
                StudentEngagement.event_id == event_id,
            )
        )
    ).scalars().first()
    if existing is not None:
        return existing
    obj = StudentEngagement(student_id=student_id, event_id=event_id, **defaults)
    session.add(obj)
    await session.flush()
    return obj


async def _ensure_notification(
    session: AsyncSession, user_id: UUID, title: str, **defaults: Any
) -> None:
    existing = (
        await session.execute(
            select(Notification).where(Notification.user_id == user_id, Notification.title == title)
        )
    ).scalars().first()
    if existing is None:
        session.add(Notification(user_id=user_id, title=title, **defaults))


async def _ensure_audit(
    session: AsyncSession, entity_type: str, entity_id: UUID, action: str, **defaults: Any
) -> None:
    existing = (
        await session.execute(
            select(AuditLog).where(
                AuditLog.entity_type == entity_type,
                AuditLog.entity_id == entity_id,
                AuditLog.action == action,
            )
        )
    ).scalars().first()
    if existing is None:
        session.add(AuditLog(entity_type=entity_type, entity_id=entity_id, action=action, **defaults))


async def run_seed() -> None:
    """Populate demo users and comprehensive test scenarios idempotently."""
    now = datetime.now(UTC)
    today = date.today()

    async with AsyncSessionLocal() as session:
        users_by_role: dict[UserRole, User] = {}
        seeded_credentials: list[tuple[str, str, str, str]] = []

        for email, full_name, raw_password, role, region_scope in SEED_USERS:
            user = (await session.execute(select(User).where(User.email == email))).scalar_one_or_none()
            if user is None:
                user = User(
                    email=email,
                    full_name=full_name,
                    password_hash=hash_password(raw_password),
                    role=role.value,
                    region_scope=region_scope,
                )
                session.add(user)
                await session.flush()
            users_by_role[role] = user
            seeded_credentials.append((role.value, str(user.id), email, raw_password))

        admin = users_by_role[UserRole.ADMIN]
        pm_user = users_by_role[UserRole.PARTNERSHIP_MANAGER]
        coord_user = users_by_role[UserRole.COORDINATOR]

        # 1. IITM-001 (Strategic, Active pulse, Tamil Nadu / South)
        iitm = await _get_or_create_college(
            session,
            "IITM-001",
            name="Sample Institute of Technology",
            college_type=CollegeType.ENGINEERING,
            tier=CollegeTier.STRATEGIC,
            status=CollegeStatus.ACTIVE,
            city="Chennai",
            state="Tamil Nadu",
            country="India",
            website="https://example.edu",
            accreditation_meta={
                "naac_grade": "A++",
                "nirf_rank": 12,
                "autonomous": True,
                "demanded_skills": ["Cloud", "FastAPI", "Python"],
                "offered_skills": ["Python", "Cloud"],
                "last_meaningful_touch_at": (now - timedelta(days=4)).isoformat(),
            },
            relationship_score=86,
            account_owner_id=admin.id,
        )
        iitm_cse = await _get_or_create_department(
            session,
            iitm.id,
            "Computer Science & Engineering",
            student_strength=240,
            metadata_={"labs": ["AI/ML Lab", "Cloud Sandbox"]},
        )
        await _get_or_create_contact(
            session,
            iitm.id,
            "placements@example.edu",
            department_id=None,
            full_name="Dr. Priya Raman",
            designation="Dean of Corporate Relations & Placements",
            role_category=ContactRole.TPO,
            phone="+91-9876543210",
            is_primary=True,
            communication_prefs={"channel": "email", "timezone": "Asia/Kolkata"},
        )
        await _get_or_create_contact(
            session,
            iitm.id,
            "hod.cse@example.edu",
            department_id=iitm_cse.id,
            full_name="Prof. Arvind Narayan",
            designation="Head of CSE",
            role_category=ContactRole.HOD,
            phone="+91-9876543211",
            is_primary=False,
        )
        iitm_mou = await _get_or_create_mou(
            session,
            "CCRM-MOU-2026-0001",
            college_id=iitm.id,
            title="Annual Cloud & AI Industry Readiness Partnership",
            mou_type=MoUType.TRAINING,
            status=MoUStatus.ACTIVE,
            signed_date=today - timedelta(days=30),
            effective_date=today - timedelta(days=30),
            expiry_date=today + timedelta(days=335),
            auto_renew=True,
            notice_period_days=30,
            terms_metadata={"promised_workshops": 4, "internship_pipeline": True},
            owner_id=admin.id,
        )
        await _get_or_create_deliverable(
            session,
            iitm_mou.id,
            "Full-Stack & Cloud Workshops",
            deliverable_type=DeliverableType.WORKSHOP,
            target_count=4,
            completed_count=1,
            due_date=today + timedelta(days=300),
            status=DeliverableStatus.IN_PROGRESS,
        )

        # 2. NITK-02 (NIT Surathkal, Blackout Paused pulse, Karnataka / South)
        nitk = await _get_or_create_college(
            session,
            "NITK-02",
            name="NIT Surathkal",
            college_type=CollegeType.ENGINEERING,
            tier=CollegeTier.STRATEGIC,
            status=CollegeStatus.ACTIVE,
            city="Mangaluru",
            state="Karnataka",
            country="India",
            website="https://nitk.ac.in",
            accreditation_meta={
                "naac_grade": "A+",
                "demanded_skills": ["Python", "Kubernetes", "Cloud"],
                "offered_skills": ["Python", "SQL"],
                "last_meaningful_touch_at": (now - timedelta(days=5)).isoformat(),
                "calendar_windows": [
                    {
                        "id": str(uuid4()),
                        "label": "End-Sem Exams",
                        "window_type": "exam",
                        "start_date": (today - timedelta(days=1)).isoformat(),
                        "end_date": (today + timedelta(days=7)).isoformat(),
                    }
                ],
            },
            relationship_score=82,
            account_owner_id=pm_user.id,
        )
        nitk_cse = await _get_or_create_department(
            session,
            nitk.id,
            "Computer Science & Engineering",
            student_strength=180,
        )
        await _get_or_create_department(
            session,
            nitk.id,
            "Electronics & Communication",
            student_strength=160,
        )
        nitk_primary = await _get_or_create_contact(
            session,
            nitk.id,
            "tpo@nitk.edu.in",
            department_id=None,
            full_name="Dr. Rajesh Hegde",
            designation="Training & Placement Officer",
            role_category=ContactRole.TPO,
            phone="+91-8242473000",
            is_primary=True,
        )
        await _get_or_create_contact(
            session,
            nitk.id,
            "sneha.rao@nitk.edu.in",
            department_id=nitk_cse.id,
            full_name="Prof. Sneha Rao",
            designation="Faculty Coordinator",
            role_category=ContactRole.FACULTY_COORDINATOR,
            phone="+91-8242473001",
            is_primary=False,
        )
        nitk_mou = await _get_or_create_mou(
            session,
            "MOU-2026-NITK-05",
            college_id=nitk.id,
            title="Kubernetes & Cloud Native Lab Track",
            mou_type=MoUType.PLACEMENT,
            status=MoUStatus.ACTIVE,
            signed_date=today - timedelta(days=75),
            effective_date=today - timedelta(days=75),
            expiry_date=today + timedelta(days=290),
            auto_renew=False,
            notice_period_days=30,
            terms_metadata={"cohort_size": 120},
            owner_id=pm_user.id,
        )
        nitk_deliv = await _get_or_create_deliverable(
            session,
            nitk_mou.id,
            "Campus Cloud Bootcamps",
            deliverable_type=DeliverableType.WORKSHOP,
            target_count=5,
            completed_count=1,
            due_date=today + timedelta(days=180),
            status=DeliverableStatus.IN_PROGRESS,
        )
        await _get_or_create_mou(
            session,
            "MOU-2026-NITK-00",
            college_id=nitk.id,
            title="Winter Research Internship Agreement",
            mou_type=MoUType.RESEARCH,
            status=MoUStatus.UNDER_REVIEW,
            effective_date=today,
            expiry_date=today + timedelta(days=365),
            auto_renew=False,
            notice_period_days=30,
            owner_id=pm_user.id,
        )
        await _get_or_create_event(
            session,
            nitk.id,
            "Cloud-Native Architecture Workshop",
            mou_id=nitk_mou.id,
            deliverable_id=nitk_deliv.id,
            event_type=EventType.WORKSHOP,
            mode=EventMode.ON_CAMPUS,
            venue_or_link="Silver Jubilee Auditorium",
            start_at=now + timedelta(days=18),
            end_at=now + timedelta(days=18, hours=4),
            capacity=120,
            status=EventStatus.PLANNED,
            organizer_id=coord_user.id,
            primary_faculty_id=nitk_primary.id,
        )
        await _get_or_create_student(
            session,
            nitk.id,
            "23CS104",
            department_id=nitk_cse.id,
            full_name="Meera Krishnan",
            email="meera.k@nitk.edu.in",
            graduation_year=2027,
            cgpa=Decimal("9.12"),
            skills=["Python", "SQL", "Docker"],
        )

        # 3. PSG-04 (Dormant pulse, Zombie MoU, Tamil Nadu / South)
        psg = await _get_or_create_college(
            session,
            "PSG-04",
            name="PSG College of Technology",
            college_type=CollegeType.ENGINEERING,
            tier=CollegeTier.TIER_1,
            status=CollegeStatus.ACTIVE,
            city="Coimbatore",
            state="Tamil Nadu",
            country="India",
            website="https://psgtech.edu",
            accreditation_meta={
                "naac_grade": "A++",
                "demanded_skills": ["GenAI", "FastAPI", "React"],
                "offered_skills": ["React"],
                "last_meaningful_touch_at": (now - timedelta(days=40)).isoformat(),
            },
            relationship_score=44,
            account_owner_id=pm_user.id,
        )
        psg_rob = await _get_or_create_department(
            session,
            psg.id,
            "Robotics & Automation",
            student_strength=140,
        )
        await _get_or_create_contact(
            session,
            psg.id,
            "anand.tpo@psgtech.edu",
            department_id=None,
            full_name="Dr. Anand Kumar",
            designation="Placement Director",
            role_category=ContactRole.TPO,
            phone="+91-4222572177",
            is_primary=True,
        )
        await _get_or_create_contact(
            session,
            psg.id,
            "meenakshi.rob@psgtech.edu",
            department_id=psg_rob.id,
            full_name="Dr. Meenakshi Sundaram",
            designation="Head of Robotics",
            role_category=ContactRole.HOD,
            is_primary=False,
        )
        zombie_mou = await _get_or_create_mou(
            session,
            "MOU-2025-PSG-03",
            college_id=psg.id,
            title="Robotics & Cloud Campus Alliance",
            mou_type=MoUType.TRAINING,
            status=MoUStatus.ACTIVE,
            signed_date=today - timedelta(days=120),
            effective_date=today - timedelta(days=120),
            expiry_date=today + timedelta(days=245),
            auto_renew=False,
            notice_period_days=30,
            terms_metadata={},
            owner_id=pm_user.id,
        )
        await _get_or_create_deliverable(
            session,
            zombie_mou.id,
            "Faculty & Robotics Bootcamps",
            deliverable_type=DeliverableType.WORKSHOP,
            target_count=4,
            completed_count=0,
            due_date=today + timedelta(days=90),
            status=DeliverableStatus.OVERDUE,
        )
        psg_enq = await _get_or_create_enquiry(
            session,
            psg.id,
            "Robotics & GenAI Revival Workshop",
            source=EnquirySource.REFERRAL,
            enquiry_type=EnquiryType.WORKSHOP_REQUEST,
            description="Campus coordinator requested scheduling support for next semester.",
            priority=Priority.HIGH,
            status=EnquiryStatus.QUALIFIED,
            assigned_to=coord_user.id,
            sla_due_at=now + timedelta(days=4),
            custom_fields={
                "ball_in_court": "college",
                "stage_entered_at": (now - timedelta(days=4)).isoformat(),
                "corporate_wait_days": 2.0,
                "college_wait_days": 3.5,
                "stage_wait_breakdown": {"new:corporate": 2.0, "qualified:college": 3.5},
            },
        )
        await _get_or_create_activity(
            session,
            psg.id,
            "On-campus faculty revival sync",
            enquiry_id=psg_enq.id,
            mou_id=zombie_mou.id,
            activity_type=ActivityType.CAMPUS_VISIT,
            notes="Confirm lab availability with Dr. Anand Kumar and reactivate deliverable schedule.",
            status=ActivityStatus.SCHEDULED,
            scheduled_at=now + timedelta(days=1),
            next_follow_up_at=now + timedelta(days=2),
            owner_id=coord_user.id,
        )
        await _get_or_create_student(
            session,
            psg.id,
            "22CS041",
            department_id=psg_rob.id,
            full_name="Karthik Iyer",
            email="karthik.iyer@psgtech.edu",
            graduation_year=2026,
            cgpa=Decimal("8.75"),
            skills=["React", "Python"],
        )

        # 4. VIT-03 (VIT Vellore, Cooling pulse, Expiring Soon MoU, Active Event + Sessions + Certificates)
        vit = await _get_or_create_college(
            session,
            "VIT-03",
            name="VIT Vellore",
            college_type=CollegeType.UNIVERSITY,
            tier=CollegeTier.STRATEGIC,
            status=CollegeStatus.ACTIVE,
            city="Vellore",
            state="Tamil Nadu",
            country="India",
            website="https://vit.ac.in",
            accreditation_meta={
                "naac_grade": "A++",
                "demanded_skills": ["GenAI", "Kubernetes", "PostgreSQL"],
                "offered_skills": ["Python", "React"],
                "last_meaningful_touch_at": (now - timedelta(days=20)).isoformat(),
            },
            relationship_score=64,
            account_owner_id=pm_user.id,
        )
        vit_scope = await _get_or_create_department(
            session,
            vit.id,
            "School of Computer Science",
            student_strength=650,
        )
        vit_primary = await _get_or_create_contact(
            session,
            vit.id,
            "pat@vit.ac.in",
            department_id=None,
            full_name="Dr. Suresh Babu",
            designation="Director of Placements",
            role_category=ContactRole.TPO,
            phone="+91-4162202100",
            is_primary=True,
        )
        await _get_or_create_contact(
            session,
            vit.id,
            "divya.nair@vit.ac.in",
            department_id=vit_scope.id,
            full_name="Prof. Divya Nair",
            designation="Industry Partnership Coordinator",
            role_category=ContactRole.FACULTY_COORDINATOR,
            is_primary=False,
        )
        vit_mou = await _get_or_create_mou(
            session,
            "MOU-2025-VIT-04",
            college_id=vit.id,
            title="Annual Full-Stack & GenAI Talent Alliance",
            mou_type=MoUType.PLACEMENT,
            status=MoUStatus.EXPIRING_SOON,
            signed_date=today - timedelta(days=345),
            effective_date=today - timedelta(days=345),
            expiry_date=today + timedelta(days=18),
            auto_renew=True,
            notice_period_days=30,
            terms_metadata={"minimum_hiring_cohort": 25},
            owner_id=pm_user.id,
        )
        vit_deliv = await _get_or_create_deliverable(
            session,
            vit_mou.id,
            "Full-Stack Campus Hackathon",
            deliverable_type=DeliverableType.WORKSHOP,
            target_count=3,
            completed_count=1,
            due_date=today + timedelta(days=15),
            status=DeliverableStatus.IN_PROGRESS,
        )
        vit_event = await _get_or_create_event(
            session,
            vit.id,
            "GenAI & Rust Campus Hackathon",
            mou_id=vit_mou.id,
            deliverable_id=vit_deliv.id,
            event_type=EventType.HACKATHON,
            mode=EventMode.HYBRID,
            venue_or_link="Anna Auditorium & Zoom Bridge",
            start_at=now + timedelta(days=10),
            end_at=now + timedelta(days=11),
            capacity=200,
            status=EventStatus.REGISTRATION_OPEN,
            organizer_id=coord_user.id,
            primary_faculty_id=vit_primary.id,
        )
        await _get_or_create_session(
            session,
            vit_event.id,
            "Opening Keynote and Problem Statements",
            speaker_name="Arjun Deshpande",
            speaker_affiliation="Principal Architect",
            track_name="Main Track",
            session_start=now + timedelta(days=10, hours=1),
            session_end=now + timedelta(days=10, hours=2),
        )
        await _get_or_create_session(
            session,
            vit_event.id,
            "Hands-On GenAI Agents Build Sprint",
            speaker_name="Priya Manager",
            speaker_affiliation="CCRM Solutions",
            track_name="AI Track",
            session_start=now + timedelta(days=10, hours=3),
            session_end=now + timedelta(days=10, hours=6),
        )
        st_aarav = await _get_or_create_student(
            session,
            vit.id,
            "22BCE101",
            department_id=vit_scope.id,
            full_name="Aarav Sharma",
            email="aarav.sharma@vitstudent.ac.in",
            graduation_year=2026,
            cgpa=Decimal("9.20"),
            skills=["GenAI", "Python", "FastAPI"],
        )
        st_neha = await _get_or_create_student(
            session,
            vit.id,
            "22BCE102",
            department_id=vit_scope.id,
            full_name="Neha Verma",
            email="neha.verma@vitstudent.ac.in",
            graduation_year=2026,
            cgpa=Decimal("8.85"),
            skills=["React", "TypeScript"],
        )
        st_rohan = await _get_or_create_student(
            session,
            vit.id,
            "23BCE215",
            department_id=vit_scope.id,
            full_name="Rohan Kulkarni",
            email="rohan.k@vitstudent.ac.in",
            graduation_year=2027,
            cgpa=Decimal("8.40"),
            skills=["Python", "Cloud"],
        )
        await _get_or_create_engagement(
            session,
            st_aarav.id,
            vit_event.id,
            registration_status=RegistrationStatus.CERTIFIED,
            attendance_marked_at=now - timedelta(hours=4),
            assessment_score=Decimal("94.00"),
            feedback_rating=5,
            feedback_comment="Practical GenAI workflows with clear production benchmarks.",
            certificate_code="CCRM-VIT2026-0001",
        )
        await _get_or_create_engagement(
            session,
            st_neha.id,
            vit_event.id,
            registration_status=RegistrationStatus.ATTENDED,
            attendance_marked_at=now - timedelta(hours=3),
            assessment_score=Decimal("88.50"),
            feedback_rating=5,
            feedback_comment="Great mentor feedback on API latency tuning.",
        )
        await _get_or_create_engagement(
            session,
            st_rohan.id,
            vit_event.id,
            registration_status=RegistrationStatus.REGISTERED,
        )
        await _get_or_create_enquiry(
            session,
            vit.id,
            "First-Year Coding Readiness Series",
            source=EnquirySource.WEBSITE,
            enquiry_type=EnquiryType.WORKSHOP_REQUEST,
            description="Inbound request from VIT SCOPE for fresher programming workshops.",
            priority=Priority.MEDIUM,
            status=EnquiryStatus.NEW,
            assigned_to=coord_user.id,
            sla_due_at=now + timedelta(days=3),
            custom_fields={
                "ball_in_court": "corporate",
                "stage_entered_at": (now - timedelta(days=2)).isoformat(),
                "corporate_wait_days": 2.5,
                "college_wait_days": 0.0,
            },
        )
        await _get_or_create_enquiry(
            session,
            vit.id,
            "Annual Cloud & AI Conclave",
            source=EnquirySource.EVENT,
            enquiry_type=EnquiryType.NEW_PARTNERSHIP,
            description="Converted joint hackathon sponsorship and placement track.",
            priority=Priority.MEDIUM,
            status=EnquiryStatus.CONVERTED,
            assigned_to=pm_user.id,
            converted_mou_id=vit_mou.id,
            converted_event_id=vit_event.id,
            custom_fields={
                "ball_in_court": "college",
                "stage_entered_at": (now - timedelta(days=1)).isoformat(),
                "corporate_wait_days": 1.5,
                "college_wait_days": 2.0,
            },
        )
        await _get_or_create_activity(
            session,
            vit.id,
            "Finalize VIT Hackathon lab schedule",
            enquiry_id=None,
            mou_id=vit_mou.id,
            event_id=vit_event.id,
            activity_type=ActivityType.MEETING,
            notes="Confirm speaker travel and lab GPU quota with Prof. Divya Nair.",
            status=ActivityStatus.SCHEDULED,
            scheduled_at=now + timedelta(days=3),
            next_follow_up_at=now + timedelta(days=3),
            owner_id=coord_user.id,
        )

        # 5. IITB-05 (IIT Bombay, West Region -> Admin & Viewer only, Draft MoU + Completed Event)
        iitb = await _get_or_create_college(
            session,
            "IITB-05",
            name="IIT Bombay",
            college_type=CollegeType.ENGINEERING,
            tier=CollegeTier.STRATEGIC,
            status=CollegeStatus.ACTIVE,
            city="Mumbai",
            state="Maharashtra",
            country="India",
            website="https://iitb.ac.in",
            accreditation_meta={
                "naac_grade": "A++",
                "nirf_rank": 3,
                "demanded_skills": ["Rust", "Kubernetes", "Cloud"],
                "offered_skills": ["Rust", "Cloud"],
                "last_meaningful_touch_at": (now - timedelta(days=2)).isoformat(),
            },
            relationship_score=91,
            account_owner_id=admin.id,
        )
        iitb_cse = await _get_or_create_department(
            session,
            iitb.id,
            "Computer Science & Engineering",
            student_strength=220,
        )
        iitb_primary = await _get_or_create_contact(
            session,
            iitb.id,
            "dean.cr@iitb.ac.in",
            department_id=None,
            full_name="Prof. Vikram Deshmukh",
            designation="Dean of Corporate Relations",
            role_category=ContactRole.DECISION_MAKER,
            phone="+91-2225767000",
            is_primary=True,
        )
        iitb_mou = await _get_or_create_mou(
            session,
            "MOU-2026-IITB-01",
            college_id=iitb.id,
            title="Systems Programming & Distributed Cloud Residency",
            mou_type=MoUType.RESEARCH,
            status=MoUStatus.DRAFT,
            effective_date=today + timedelta(days=5),
            expiry_date=today + timedelta(days=370),
            auto_renew=False,
            notice_period_days=45,
            owner_id=admin.id,
        )
        await _get_or_create_deliverable(
            session,
            iitb_mou.id,
            "Systems Programming Residency",
            deliverable_type=DeliverableType.FDP,
            target_count=2,
            completed_count=0,
            due_date=today + timedelta(days=180),
            status=DeliverableStatus.PENDING,
        )
        iitb_event = await _get_or_create_event(
            session,
            iitb.id,
            "Distributed Systems Bootcamp",
            event_type=EventType.FDP,
            mode=EventMode.ON_CAMPUS,
            venue_or_link="Victor Menezes Convention Centre",
            start_at=now - timedelta(days=15),
            end_at=now - timedelta(days=14),
            capacity=80,
            status=EventStatus.COMPLETED,
            organizer_id=admin.id,
            primary_faculty_id=iitb_primary.id,
            feedback_summary={"responses": 2, "avg_rating": 4.8, "nps": 75},
        )
        st_iitb = await _get_or_create_student(
            session,
            iitb.id,
            "22B0901",
            department_id=iitb_cse.id,
            full_name="Siddharth Kulkarni",
            email="siddharth@cse.iitb.ac.in",
            graduation_year=2026,
            cgpa=Decimal("9.50"),
            skills=["Rust", "Cloud", "Python"],
        )
        await _get_or_create_engagement(
            session,
            st_iitb.id,
            iitb_event.id,
            registration_status=RegistrationStatus.CERTIFIED,
            attendance_marked_at=now - timedelta(days=15),
            assessment_score=Decimal("97.50"),
            feedback_rating=5,
            feedback_comment="Deep systems case studies directly relevant to distributed storage.",
            certificate_code="CCRM-IITB2026-0001",
        )
        await _get_or_create_enquiry(
            session,
            iitb.id,
            "Systems & Rust Summer Residency",
            source=EnquirySource.INBOUND_EMAIL,
            enquiry_type=EnquiryType.NEW_PARTNERSHIP,
            description="Research lab fellowship inquiry from IIT Bombay CSE.",
            priority=Priority.HIGH,
            status=EnquiryStatus.NEW,
            assigned_to=admin.id,
            sla_due_at=now + timedelta(days=2),
            custom_fields={
                "ball_in_court": "corporate",
                "stage_entered_at": (now - timedelta(days=4)).isoformat(),
                "corporate_wait_days": 4.0,
                "college_wait_days": 0.0,
            },
        )

        # 6. MSRIT-06 (Over-Performing MoU, Proposal Sent + Lost enquiries, Overdue Follow-Up, Tier 2 South)
        msrit = await _get_or_create_college(
            session,
            "MSRIT-06",
            name="MS Ramaiah Institute of Technology",
            college_type=CollegeType.ENGINEERING,
            tier=CollegeTier.TIER_2,
            status=CollegeStatus.ACTIVE,
            city="Bengaluru",
            state="Karnataka",
            country="India",
            website="https://msrit.edu",
            accreditation_meta={
                "naac_grade": "A+",
                "demanded_skills": ["FastAPI", "Python", "PostgreSQL"],
                "offered_skills": ["Python", "FastAPI"],
                "last_meaningful_touch_at": (now - timedelta(days=8)).isoformat(),
            },
            relationship_score=78,
            account_owner_id=pm_user.id,
        )
        msrit_ise = await _get_or_create_department(
            session,
            msrit.id,
            "Information Science & Engineering",
            student_strength=180,
        )
        msrit_primary = await _get_or_create_contact(
            session,
            msrit.id,
            "placements@msrit.edu",
            department_id=None,
            full_name="Dr. Savitha Murthy",
            designation="Head of Training & Placements",
            role_category=ContactRole.TPO,
            phone="+91-8023600822",
            is_primary=True,
        )
        msrit_mou = await _get_or_create_mou(
            session,
            "MOU-2026-MSRIT-02",
            college_id=msrit.id,
            title="FastAPI & Backend Engineering Accelerated Track",
            mou_type=MoUType.TRAINING,
            status=MoUStatus.ACTIVE,
            signed_date=today - timedelta(days=90),
            effective_date=today - timedelta(days=90),
            expiry_date=today + timedelta(days=275),
            auto_renew=True,
            notice_period_days=30,
            owner_id=pm_user.id,
        )
        await _get_or_create_deliverable(
            session,
            msrit_mou.id,
            "Backend API Workshops",
            deliverable_type=DeliverableType.WORKSHOP,
            target_count=2,
            completed_count=2,
            due_date=today + timedelta(days=120),
            status=DeliverableStatus.FULFILLED,
        )
        msrit_deliv2 = await _get_or_create_deliverable(
            session,
            msrit_mou.id,
            "Capstone Architecture Reviews",
            deliverable_type=DeliverableType.PLACEMENT_DRIVE,
            target_count=2,
            completed_count=1,
            due_date=today + timedelta(days=200),
            status=DeliverableStatus.IN_PROGRESS,
        )
        msrit_event = await _get_or_create_event(
            session,
            msrit.id,
            "Backend FastAPI Intensive",
            mou_id=msrit_mou.id,
            deliverable_id=msrit_deliv2.id,
            event_type=EventType.WORKSHOP,
            mode=EventMode.VIRTUAL,
            venue_or_link="https://meet.ccrm.org/msrit-fastapi",
            start_at=now - timedelta(days=10),
            end_at=now - timedelta(days=10) + timedelta(hours=3),
            capacity=150,
            status=EventStatus.COMPLETED,
            organizer_id=coord_user.id,
            primary_faculty_id=msrit_primary.id,
            feedback_summary={"responses": 3, "avg_rating": 4.9, "nps": 85},
        )
        st_msrit = await _get_or_create_student(
            session,
            msrit.id,
            "1MS22IS042",
            department_id=msrit_ise.id,
            full_name="Varun Bhat",
            email="varun.bhat@msrit.edu",
            graduation_year=2026,
            cgpa=Decimal("8.95"),
            skills=["Python", "FastAPI", "PostgreSQL"],
        )
        await _get_or_create_engagement(
            session,
            st_msrit.id,
            msrit_event.id,
            registration_status=RegistrationStatus.CERTIFIED,
            attendance_marked_at=now - timedelta(days=10),
            assessment_score=Decimal("92.00"),
            feedback_rating=5,
            feedback_comment="Clear walkthrough on async SQLAlchemy and FastAPI OpenAPI contracts.",
            certificate_code="CCRM-MSRIT-0001",
        )
        await _get_or_create_enquiry(
            session,
            msrit.id,
            "Campus Microservices & Placement Drive",
            source=EnquirySource.REFERRAL,
            enquiry_type=EnquiryType.CAMPUS_HIRING,
            description="Proposal shared for final-year backend engineering hiring drive.",
            priority=Priority.URGENT,
            status=EnquiryStatus.PROPOSAL_SENT,
            assigned_to=pm_user.id,
            sla_due_at=now - timedelta(days=1),
            custom_fields={
                "ball_in_court": "corporate",
                "stage_entered_at": (now - timedelta(days=5)).isoformat(),
                "corporate_wait_days": 5.0,
                "college_wait_days": 1.5,
            },
        )
        await _get_or_create_enquiry(
            session,
            msrit.id,
            "Legacy ERP Training Batch",
            source=EnquirySource.COLD_OUTREACH,
            enquiry_type=EnquiryType.WORKSHOP_REQUEST,
            description="Closed due to curriculum shift toward cloud-native courses.",
            priority=Priority.LOW,
            status=EnquiryStatus.LOST,
            assigned_to=pm_user.id,
            custom_fields={
                "ball_in_court": "college",
                "stage_entered_at": (now - timedelta(days=14)).isoformat(),
                "corporate_wait_days": 1.0,
                "college_wait_days": 14.0,
            },
        )
        await _get_or_create_activity(
            session,
            msrit.id,
            "Send revised MoU addendum to Dean",
            activity_type=ActivityType.EMAIL,
            notes="Overdue SLA action awaiting revised seat commitment clause.",
            status=ActivityStatus.OVERDUE,
            scheduled_at=now - timedelta(days=3),
            next_follow_up_at=now - timedelta(days=3),
            owner_id=coord_user.id,
        )
        await _get_or_create_activity(
            session,
            nitk.id,
            "Initial partnership alignment briefing",
            activity_type=ActivityType.CALL,
            notes="Completed syllabus review with Dr. Rajesh Hegde.",
            status=ActivityStatus.COMPLETED,
            outcome=ActivityOutcome.POSITIVE,
            scheduled_at=now - timedelta(days=6),
            completed_at=now - timedelta(days=5),
            owner_id=pm_user.id,
        )

        # 7. Sample Completed RosterImportJob
        existing_job = (
            await session.execute(
                select(RosterImportJob).where(RosterImportJob.celery_task_id == "seed-vit-roster-2026-01")
            )
        ).scalar_one_or_none()
        if existing_job is None:
            session.add(
                RosterImportJob(
                    college_id=vit.id,
                    event_id=vit_event.id,
                    uploaded_by=coord_user.id,
                    celery_task_id="seed-vit-roster-2026-01",
                    file_url="uploads/vit_vellore_hackathon_cohort.csv",
                    status=JobStatus.PARTIAL_FAILURE,
                    total_rows=25,
                    success_rows=23,
                    failed_rows=2,
                    error_report=[
                        {"row": 14, "error": "Missing student email address"},
                        {"row": 21, "error": "Invalid graduation_year format"},
                    ],
                    completed_at=now - timedelta(hours=6),
                )
            )

        # 8. Notifications across admin, pm, and coord roles
        await _ensure_notification(
            session,
            pm_user.id,
            "Zombie MoU Alert: MOU-2025-PSG-03",
            category=NotificationCategory.MOU_EXPIRY,
            message="PSG College of Technology MoU has been active 120 days with 0 deliverables completed.",
            entity_ref={"entity_type": "mou", "entity_id": str(zombie_mou.id)},
            is_read=False,
        )
        await _ensure_notification(
            session,
            pm_user.id,
            "MoU Expiring Soon: MOU-2025-VIT-04",
            category=NotificationCategory.MOU_EXPIRY,
            message="VIT Vellore agreement expires in 18 days with 1 of 3 deliverables completed.",
            entity_ref={"entity_type": "mou", "entity_id": str(vit_mou.id)},
            is_read=False,
        )
        await _ensure_notification(
            session,
            pm_user.id,
            "Academic Pulse Cooling: VIT Vellore",
            category=NotificationCategory.FOLLOW_UP_DUE,
            message="VIT Vellore has 10 days remaining in its 30-day meaningful touch window.",
            entity_ref={"entity_type": "college", "entity_id": str(vit.id)},
            is_read=False,
        )
        await _ensure_notification(
            session,
            admin.id,
            "Portfolio Summary: Zombie MoU and SLA Queue",
            category=NotificationCategory.ENQUIRY_SLA,
            message="1 Zombie MoU, 1 expiring MoU, and 1 overdue SLA enquiry need leadership review.",
            entity_ref={"entity_type": "mou", "entity_id": str(zombie_mou.id)},
            is_read=False,
        )
        await _ensure_notification(
            session,
            admin.id,
            "Roster Import Partial Complete: VIT Vellore",
            category=NotificationCategory.IMPORT_COMPLETE,
            message="Processed 25 student rows with 23 succeeded and 2 flagged for cleanup.",
            entity_ref={"entity_type": "event", "entity_id": str(vit_event.id)},
            is_read=True,
        )
        await _ensure_notification(
            session,
            coord_user.id,
            "Overdue Follow-Up: Send revised MoU addendum",
            category=NotificationCategory.FOLLOW_UP_DUE,
            message="Scheduled follow-up for MS Ramaiah Institute of Technology is 3 days overdue.",
            entity_ref={"entity_type": "college", "entity_id": str(msrit.id)},
            is_read=False,
        )
        await _ensure_notification(
            session,
            coord_user.id,
            "Upcoming Event Prep: GenAI & Rust Campus Hackathon",
            category=NotificationCategory.FOLLOW_UP_DUE,
            message="3 students currently tracked for VIT Vellore hackathon starting in 10 days.",
            entity_ref={"entity_type": "event", "entity_id": str(vit_event.id)},
            is_read=False,
        )

        # 9. Audit Logs for Admin Governance screen
        await _ensure_audit(
            session,
            "college",
            iitb.id,
            AuditAction.CREATE,
            actor_id=admin.id,
            diff_payload={"after": {"code": "IITB-05", "name": "IIT Bombay", "tier": "strategic"}},
        )
        await _ensure_audit(
            session,
            "mou",
            vit_mou.id,
            AuditAction.STATUS_CHANGE,
            actor_id=pm_user.id,
            diff_payload={"before": {"status": "active"}, "after": {"status": "expiring_soon"}},
        )
        await _ensure_audit(
            session,
            "enquiry",
            psg_enq.id,
            AuditAction.UPDATE,
            actor_id=coord_user.id,
            diff_payload={"after": {"status": "qualified", "ball_in_court": "college"}},
        )

        await session.commit()
        for role_name, user_id, email, raw_password in seeded_credentials:
            print(f"{role_name} | id={user_id} | email={email} | password={raw_password}")


if __name__ == "__main__":
    asyncio.run(run_seed())
