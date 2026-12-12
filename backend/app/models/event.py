"""Event, EventSession, Student, and StudentEngagement ORM models."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import SoftDeleteMixin, TimestampMixin, UUIDMixin
from app.models.enums import EventStatus, RegistrationStatus


class Event(UUIDMixin, TimestampMixin, SoftDeleteMixin, Base):
    """Workshop, hackathon, webinar, guest lecture, FDP, or campus drive."""

    __tablename__ = "events"
    __table_args__ = (
        CheckConstraint("end_at > start_at", name="ck_events_window"),
        CheckConstraint("capacity IS NULL OR capacity > 0", name="ck_events_capacity"),
    )

    college_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("colleges.id", ondelete="RESTRICT"),
        nullable=False,
    )
    mou_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("mous.id", ondelete="SET NULL"),
        nullable=True,
    )
    deliverable_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("mou_deliverables.id", ondelete="SET NULL"),
        nullable=True,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    mode: Mapped[str] = mapped_column(String(20), nullable=False)
    venue_or_link: Mapped[str | None] = mapped_column(Text, nullable=True)
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    capacity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default=EventStatus.PLANNED, server_default=EventStatus.PLANNED
    )
    organizer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    primary_faculty_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("institutional_contacts.id", ondelete="SET NULL"),
        nullable=True,
    )
    form_schema: Mapped[list[Any]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    feedback_summary: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )

    college = relationship("College", back_populates="events")
    mou = relationship("MoU", back_populates="events")
    deliverable = relationship("MoUDeliverable", back_populates="events")
    organizer = relationship("User", back_populates="organized_events")
    primary_faculty = relationship("InstitutionalContact", back_populates="coordinated_events")
    sessions = relationship("EventSession", back_populates="event", cascade="all, delete-orphan")
    engagements = relationship("StudentEngagement", back_populates="event", cascade="all, delete-orphan")
    follow_up_activities = relationship("FollowUpActivity", back_populates="event")
    roster_import_jobs = relationship("RosterImportJob", back_populates="event")


class EventSession(UUIDMixin, Base):
    """Individual track or speaker session inside a multi-session event/workshop."""

    __tablename__ = "event_sessions"
    __table_args__ = (
        CheckConstraint("session_end > session_start", name="ck_event_sessions_window"),
    )

    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("events.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    speaker_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    speaker_affiliation: Mapped[str | None] = mapped_column(String(150), nullable=True)
    track_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    session_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    session_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    metadata_: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, nullable=False, default=dict, server_default="{}"
    )

    event = relationship("Event", back_populates="sessions")


class Student(UUIDMixin, TimestampMixin, SoftDeleteMixin, Base):
    """College student tracked across workshops, assessments, and placements."""

    __tablename__ = "students"
    __table_args__ = (
        CheckConstraint("cgpa IS NULL OR (cgpa >= 0.00 AND cgpa <= 10.00)", name="ck_students_cgpa"),
        Index(
            "uq_students_active_roll",
            "college_id",
            "roll_number",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index(
            "uq_students_active_email",
            "college_id",
            "email",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index(
            "ix_students_skills_gin",
            "skills",
            postgresql_using="gin",
            postgresql_ops={"skills": "jsonb_path_ops"},
        ),
    )

    college_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("colleges.id", ondelete="RESTRICT"),
        nullable=False,
    )
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("departments.id", ondelete="SET NULL"),
        nullable=True,
    )
    roll_number: Mapped[str] = mapped_column(String(60), nullable=False)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    graduation_year: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    cgpa: Mapped[Decimal | None] = mapped_column(Numeric(4, 2), nullable=True)
    skills: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list, server_default="[]")
    profile_meta: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )

    college = relationship("College", back_populates="students")
    department = relationship("Department", back_populates="students")
    engagements = relationship("StudentEngagement", back_populates="student", cascade="all, delete-orphan")


class StudentEngagement(UUIDMixin, Base):
    """Participation, attendance, assessment, feedback, and certificate record."""

    __tablename__ = "student_engagements"
    __table_args__ = (
        UniqueConstraint("student_id", "event_id", name="uq_student_engagement_event"),
        CheckConstraint(
            "feedback_rating IS NULL OR (feedback_rating >= 1 AND feedback_rating <= 5)",
            name="ck_student_engagements_rating",
        ),
    )

    student_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
    )
    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("events.id", ondelete="CASCADE"),
        nullable=False,
    )
    registration_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default=RegistrationStatus.REGISTERED,
        server_default=RegistrationStatus.REGISTERED,
    )
    attendance_marked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    assessment_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    feedback_rating: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    feedback_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    submission_answers: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )
    certificate_code: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    student = relationship("Student", back_populates="engagements")
    event = relationship("Event", back_populates="engagements")
