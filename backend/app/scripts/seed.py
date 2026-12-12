"""Idempotent seed script for initial CCRM admin and sample partnership data."""

import asyncio
from datetime import date, timedelta

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.security import hash_password
from app.models.college import College, Department, InstitutionalContact
from app.models.enums import (
    CollegeStatus,
    CollegeTier,
    CollegeType,
    ContactRole,
    DeliverableType,
    MoUStatus,
    MoUType,
    UserRole,
)
from app.models.mou import MoU, MoUDeliverable
from app.models.user import User


SEED_USERS = [
    ("admin@ccrm.org", "CCRM Admin", "ChangeMe123!", UserRole.ADMIN, "National"),
    ("pm@ccrm.org", "Priya Manager", "ManagerPass123!", UserRole.PARTNERSHIP_MANAGER, "South"),
    ("coord@ccrm.org", "Karthik Coordinator", "CoordPass123!", UserRole.COORDINATOR, "South"),
    ("viewer@ccrm.org", "Ananya Viewer", "ViewerPass123!", UserRole.VIEWER, "National"),
]


async def run_seed() -> None:
    """Populate initial demo users across all 4 roles plus sample college and MoU if absent."""
    async with AsyncSessionLocal() as session:
        users_by_role: dict[UserRole, User] = {}
        seeded_credentials: list[tuple[str, str, str, str]] = []

        for email, full_name, raw_password, role, region_scope in SEED_USERS:
            existing = await session.execute(select(User).where(User.email == email))
            user = existing.scalar_one_or_none()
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

        existing_college = await session.execute(select(College).where(College.code == "IITM-001"))
        if existing_college.scalar_one_or_none() is None:
            college = College(
                name="Sample Institute of Technology",
                code="IITM-001",
                college_type=CollegeType.ENGINEERING,
                tier=CollegeTier.STRATEGIC,
                status=CollegeStatus.ACTIVE,
                city="Chennai",
                state="Tamil Nadu",
                country="India",
                website="https://example.edu",
                accreditation_meta={"naac_grade": "A++", "nirf_rank": 12, "autonomous": True},
                relationship_score=86,
                account_owner_id=admin.id,
            )
            session.add(college)
            await session.flush()

            cse = Department(
                college_id=college.id,
                name="Computer Science & Engineering",
                student_strength=240,
                metadata_={"labs": ["AI/ML Lab", "Cloud Sandbox"]},
            )
            session.add(cse)
            await session.flush()

            tpo = InstitutionalContact(
                college_id=college.id,
                department_id=None,
                full_name="Dr. Priya Raman",
                designation="Dean — Corporate Relations & Placements",
                role_category=ContactRole.TPO,
                email="placements@example.edu",
                phone="+91-9876543210",
                is_primary=True,
                communication_prefs={"channel": "email", "timezone": "Asia/Kolkata"},
            )
            session.add(tpo)

            today = date.today()
            mou = MoU(
                college_id=college.id,
                mou_number="CCRM-MOU-2026-0001",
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
            session.add(mou)
            await session.flush()

            session.add(
                MoUDeliverable(
                    mou_id=mou.id,
                    title="Full-Stack & Cloud Workshops",
                    deliverable_type=DeliverableType.WORKSHOP,
                    target_count=4,
                    completed_count=1,
                    due_date=today + timedelta(days=300),
                )
            )

        await session.commit()
        for role_name, user_id, email, raw_password in seeded_credentials:
            print(f"{role_name} | id={user_id} | email={email} | password={raw_password}")


if __name__ == "__main__":
    asyncio.run(run_seed())
