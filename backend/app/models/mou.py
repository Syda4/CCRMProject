"""MoU, MoUDeliverable, and MoUAlertLog ORM models."""

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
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
from app.models.enums import DeliverableStatus, MoUStatus


class MoU(UUIDMixin, TimestampMixin, SoftDeleteMixin, Base):
    """Memorandum of Understanding between organization and college."""

    __tablename__ = "mous"
    __table_args__ = (
        CheckConstraint("expiry_date >= effective_date", name="ck_mous_dates"),
        CheckConstraint("notice_period_days >= 0", name="ck_mous_notice_days"),
        Index(
            "ix_mous_active_expiry",
            "expiry_date",
            postgresql_where=text("status IN ('active', 'expiring_soon') AND deleted_at IS NULL"),
        ),
    )

    college_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("colleges.id", ondelete="RESTRICT"),
        nullable=False,
    )
    parent_mou_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("mous.id", ondelete="SET NULL"),
        nullable=True,
    )
    mou_number: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    mou_type: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default=MoUStatus.DRAFT, server_default=MoUStatus.DRAFT
    )
    signed_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    effective_date: Mapped[date] = mapped_column(Date, nullable=False)
    expiry_date: Mapped[date] = mapped_column(Date, nullable=False)
    auto_renew: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    notice_period_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30, server_default="30")
    document_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    terms_metadata: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")

    college = relationship("College", back_populates="mous")
    owner = relationship("User", back_populates="managed_mous")
    parent_mou = relationship("MoU", remote_side="MoU.id")
    deliverables = relationship("MoUDeliverable", back_populates="mou", cascade="all, delete-orphan")
    alert_logs = relationship("MoUAlertLog", back_populates="mou", cascade="all, delete-orphan")
    events = relationship("Event", back_populates="mou")
    follow_up_activities = relationship("FollowUpActivity", back_populates="mou")


class MoUDeliverable(UUIDMixin, Base):
    """Contractual deliverable pledged under an MoU."""

    __tablename__ = "mou_deliverables"
    __table_args__ = (
        CheckConstraint("target_count > 0", name="ck_mou_deliverables_target_positive"),
        CheckConstraint("completed_count >= 0", name="ck_mou_deliverables_completed_nonneg"),
    )

    mou_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("mous.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    deliverable_type: Mapped[str] = mapped_column(String(40), nullable=False)
    target_count: Mapped[int] = mapped_column(Integer, nullable=False)
    completed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default=DeliverableStatus.PENDING, server_default=DeliverableStatus.PENDING
    )

    mou = relationship("MoU", back_populates="deliverables")
    events = relationship("Event", back_populates="deliverable")


class MoUAlertLog(UUIDMixin, Base):
    """Idempotency log preventing duplicate MoU expiry notifications."""

    __tablename__ = "mou_alert_logs"
    __table_args__ = (
        UniqueConstraint("mou_id", "alert_threshold_days", name="uq_mou_alert_threshold"),
    )

    mou_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("mous.id", ondelete="CASCADE"),
        nullable=False,
    )
    alert_threshold_days: Mapped[int] = mapped_column(Integer, nullable=False)
    sent_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    recipients: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list, server_default="[]")
    celery_task_id: Mapped[str] = mapped_column(String(100), nullable=False)

    mou = relationship("MoU", back_populates="alert_logs")
