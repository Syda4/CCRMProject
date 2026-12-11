"""Enquiry and FollowUpActivity ORM models."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import SoftDeleteMixin, TimestampMixin, UUIDMixin
from app.models.enums import ActivityStatus, EnquiryStatus, Priority


class Enquiry(UUIDMixin, TimestampMixin, SoftDeleteMixin, Base):
    """Inbound or outbound partnership/workshop/hiring enquiry."""

    __tablename__ = "enquiries"
    __table_args__ = (
        Index("ix_enquiries_pipeline_sla", "status", "assigned_to", "sla_due_at"),
    )

    college_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("colleges.id", ondelete="SET NULL"),
        nullable=True,
    )
    contact_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("institutional_contacts.id", ondelete="SET NULL"),
        nullable=True,
    )
    source: Mapped[str] = mapped_column(String(40), nullable=False)
    enquiry_type: Mapped[str] = mapped_column(String(40), nullable=False)
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[str] = mapped_column(
        String(20), nullable=False, default=Priority.MEDIUM, server_default=Priority.MEDIUM
    )
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default=EnquiryStatus.NEW, server_default=EnquiryStatus.NEW
    )
    assigned_to: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    converted_mou_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("mous.id", ondelete="SET NULL"),
        nullable=True,
    )
    converted_event_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("events.id", ondelete="SET NULL"),
        nullable=True,
    )
    sla_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    custom_fields: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")

    college = relationship("College", back_populates="enquiries")
    contact = relationship("InstitutionalContact", back_populates="enquiries")
    assignee = relationship("User", back_populates="assigned_enquiries")
    follow_up_activities = relationship("FollowUpActivity", back_populates="enquiry")


class FollowUpActivity(UUIDMixin, TimestampMixin, SoftDeleteMixin, Base):
    """Scheduled or completed follow-up activity anchored to a college."""

    __tablename__ = "follow_up_activities"
    __table_args__ = (
        Index("ix_follow_up_owner_schedule", "owner_id", "status", "next_follow_up_at"),
    )

    college_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("colleges.id", ondelete="CASCADE"),
        nullable=False,
    )
    contact_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("institutional_contacts.id", ondelete="SET NULL"),
        nullable=True,
    )
    enquiry_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("enquiries.id", ondelete="SET NULL"),
        nullable=True,
    )
    mou_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("mous.id", ondelete="SET NULL"),
        nullable=True,
    )
    event_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("events.id", ondelete="SET NULL"),
        nullable=True,
    )
    activity_type: Mapped[str] = mapped_column(String(30), nullable=False)
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    outcome: Mapped[str | None] = mapped_column(String(30), nullable=True)
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_follow_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=ActivityStatus.SCHEDULED, server_default=ActivityStatus.SCHEDULED
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    college = relationship("College", back_populates="follow_up_activities")
    contact = relationship("InstitutionalContact", back_populates="follow_up_activities")
    enquiry = relationship("Enquiry", back_populates="follow_up_activities")
    mou = relationship("MoU", back_populates="follow_up_activities")
    event = relationship("Event", back_populates="follow_up_activities")
    owner = relationship("User", back_populates="follow_up_activities")
