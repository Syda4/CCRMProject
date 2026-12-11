"""College, Department, and InstitutionalContact ORM models."""

import uuid
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import SoftDeleteMixin, TimestampMixin, UUIDMixin
from app.models.enums import CollegeStatus, CollegeTier, ContactStatus


class College(UUIDMixin, TimestampMixin, SoftDeleteMixin, Base):
    """Partner college / university account."""

    __tablename__ = "colleges"
    __table_args__ = (
        CheckConstraint("relationship_score >= 0 AND relationship_score <= 100", name="ck_colleges_health_score"),
        Index("ix_colleges_location", "country", "state", "city"),
        Index("ix_colleges_accreditation_meta_gin", "accreditation_meta", postgresql_using="gin"),
    )

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    college_type: Mapped[str] = mapped_column(String(40), nullable=False)
    tier: Mapped[str] = mapped_column(
        String(20), nullable=False, default=CollegeTier.PROSPECT, server_default=CollegeTier.PROSPECT
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=CollegeStatus.ONBOARDING, server_default=CollegeStatus.ONBOARDING
    )
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    state: Mapped[str] = mapped_column(String(100), nullable=False)
    country: Mapped[str] = mapped_column(String(100), nullable=False)
    website: Mapped[str | None] = mapped_column(String(255), nullable=True)
    accreditation_meta: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )
    relationship_score: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, default=50, server_default="50"
    )
    account_owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    account_owner = relationship("User", back_populates="owned_colleges")
    departments = relationship("Department", back_populates="college", cascade="all, delete-orphan")
    contacts = relationship("InstitutionalContact", back_populates="college", cascade="all, delete-orphan")
    mous = relationship("MoU", back_populates="college")
    enquiries = relationship("Enquiry", back_populates="college")
    follow_up_activities = relationship("FollowUpActivity", back_populates="college")
    events = relationship("Event", back_populates="college")
    students = relationship("Student", back_populates="college")
    roster_import_jobs = relationship("RosterImportJob", back_populates="college")


class Department(UUIDMixin, Base):
    """Academic department within a partner college."""

    __tablename__ = "departments"
    __table_args__ = (
        UniqueConstraint("college_id", "name", name="uq_departments_college_name"),
        CheckConstraint("student_strength IS NULL OR student_strength >= 0", name="ck_departments_strength"),
    )

    college_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("colleges.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    student_strength: Mapped[int | None] = mapped_column(Integer, nullable=True)
    metadata_: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, nullable=False, default=dict, server_default="{}"
    )

    college = relationship("College", back_populates="departments")
    contacts = relationship("InstitutionalContact", back_populates="department")
    students = relationship("Student", back_populates="department")


class InstitutionalContact(UUIDMixin, TimestampMixin, SoftDeleteMixin, Base):
    """Decision maker, TPO, HoD, or faculty coordinator at a college."""

    __tablename__ = "institutional_contacts"
    __table_args__ = (
        Index(
            "uq_contacts_primary_per_college",
            "college_id",
            unique=True,
            postgresql_where=text("is_primary = true AND deleted_at IS NULL"),
        ),
        Index(
            "uq_contacts_active_email_per_college",
            "college_id",
            "email",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    college_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("colleges.id", ondelete="CASCADE"),
        nullable=False,
    )
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("departments.id", ondelete="SET NULL"),
        nullable=True,
    )
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    designation: Mapped[str] = mapped_column(String(120), nullable=False)
    role_category: Mapped[str] = mapped_column(String(40), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    linkedin_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    communication_prefs: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default=ContactStatus.ACTIVE, server_default=ContactStatus.ACTIVE
    )

    college = relationship("College", back_populates="contacts")
    department = relationship("Department", back_populates="contacts")
    enquiries = relationship("Enquiry", back_populates="contact")
    follow_up_activities = relationship("FollowUpActivity", back_populates="contact")
    coordinated_events = relationship("Event", back_populates="primary_faculty")
