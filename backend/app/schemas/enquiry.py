"""Pydantic v2 schemas for Enquiries, Follow-Up Activities, and Audit Logs."""

from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.enums import (
    ActivityOutcome,
    ActivityStatus,
    ActivityType,
    EnquirySource,
    EnquiryStatus,
    EnquiryType,
    EventMode,
    EventType,
    MoUType,
    Priority,
)
from app.schemas.mou import MoUDeliverableCreate


class EnquiryCreate(BaseModel):
    college_id: UUID | None = None
    contact_id: UUID | None = None
    source: EnquirySource
    enquiry_type: EnquiryType
    subject: str = Field(min_length=3, max_length=255)
    description: str = Field(min_length=3)
    priority: Priority = Priority.MEDIUM
    assigned_to: UUID | None = None
    sla_due_at: datetime | None = None
    ball_in_court: Literal["corporate", "college"] = "corporate"
    custom_fields: dict[str, Any] = Field(default_factory=dict)


class EnquiryUpdate(BaseModel):
    version: int = Field(ge=1)
    college_id: UUID | None = None
    contact_id: UUID | None = None
    subject: str | None = Field(default=None, min_length=3, max_length=255)
    description: str | None = Field(default=None, min_length=3)
    priority: Priority | None = None
    status: EnquiryStatus | None = None
    assigned_to: UUID | None = None
    sla_due_at: datetime | None = None
    ball_in_court: Literal["corporate", "college"] | None = None
    custom_fields: dict[str, Any] | None = None


class EnquiryConvertToMoU(BaseModel):
    version: int = Field(ge=1)
    college_id: UUID | None = None
    mou_number: str = Field(min_length=3, max_length=60)
    title: str | None = Field(default=None, min_length=3, max_length=255)
    mou_type: MoUType = MoUType.TRAINING
    effective_date: date
    expiry_date: date
    auto_renew: bool = False
    terms_metadata: dict[str, Any] = Field(default_factory=dict)
    deliverables: list[MoUDeliverableCreate] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_dates(self) -> "EnquiryConvertToMoU":
        if self.expiry_date < self.effective_date:
            raise ValueError("expiry_date must be greater than or equal to effective_date")
        return self


class EnquiryConvertToEvent(BaseModel):
    version: int = Field(ge=1)
    college_id: UUID | None = None
    title: str | None = Field(default=None, min_length=3, max_length=255)
    event_type: EventType = EventType.WORKSHOP
    mode: EventMode = EventMode.ON_CAMPUS
    venue_or_link: str | None = None
    start_at: datetime
    end_at: datetime
    capacity: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def validate_window(self) -> "EnquiryConvertToEvent":
        if self.end_at <= self.start_at:
            raise ValueError("end_at must be after start_at")
        return self


class EnquiryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    college_id: UUID | None
    contact_id: UUID | None
    source: str
    enquiry_type: str
    subject: str
    description: str
    priority: str
    status: str
    assigned_to: UUID | None
    converted_mou_id: UUID | None
    converted_event_id: UUID | None
    sla_due_at: datetime | None
    custom_fields: dict[str, Any]
    version: int
    created_at: datetime
    updated_at: datetime


class EnquiryListResponse(BaseModel):
    items: list[EnquiryRead]
    total: int
    limit: int
    offset: int


class ActivityCreate(BaseModel):
    college_id: UUID
    contact_id: UUID | None = None
    enquiry_id: UUID | None = None
    mou_id: UUID | None = None
    event_id: UUID | None = None
    activity_type: ActivityType
    subject: str = Field(min_length=2, max_length=255)
    notes: str | None = None
    scheduled_at: datetime | None = None
    next_follow_up_at: datetime | None = None
    counts_as_pulse_touch: bool = True
    owner_id: UUID | None = None


class ActivityCompleteRequest(BaseModel):
    outcome: ActivityOutcome
    notes: str | None = None
    next_follow_up_at: datetime | None = None
    refresh_pulse: bool = True


class ActivityReopenRequest(BaseModel):
    previous_college_touch_at: str | None = None


class ActivityRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    college_id: UUID
    contact_id: UUID | None
    enquiry_id: UUID | None
    mou_id: UUID | None
    event_id: UUID | None
    activity_type: str
    subject: str
    notes: str | None
    outcome: str | None
    scheduled_at: datetime | None
    completed_at: datetime | None
    next_follow_up_at: datetime | None
    status: str
    owner_id: UUID
    pulse_refreshed: bool = False
    previous_college_touch_at: str | None = None
    created_at: datetime
    updated_at: datetime


class ActivityListResponse(BaseModel):
    items: list[ActivityRead]
    total: int
    limit: int
    offset: int


class AuditLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    actor_id: UUID | None
    entity_type: str
    entity_id: UUID
    action: str
    diff_payload: dict[str, Any]
    ip_address: str | None

    @field_validator("ip_address", mode="before")
    @classmethod
    def coerce_ip_address(cls, v: Any) -> str | None:
        return str(v) if v is not None else None


class AuditLogListResponse(BaseModel):
    items: list[AuditLogRead]
    total: int
    limit: int
    offset: int
