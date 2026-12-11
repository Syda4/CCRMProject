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


async def run_seed() -> None:
    """Populate initial demo admin, college, department, contact, and MoU if absent."""
    async with AsyncSessionLocal() as session:
        existing = await session.execute(select(User).where(User.email == "admin@ccrm.local"))
        admin = existing.scalar_one_or_none()
        if admin is None:
            admin = User(
                email="admin@ccrm.local",
                full_name="CCRM Admin",
                password_hash=hash_password("ChangeMe123!"),
                role=UserRole.ADMIN,
                region_scope="National",
            )
            session.add(admin)
            await session.flush()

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


if __name__ == "__main__":
    asyncio.run(run_seed())
