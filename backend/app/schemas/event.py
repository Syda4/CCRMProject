"""Pydantic v2 schemas for Events, Sessions, Students, Engagements, Rosters, and Notifications."""

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

from app.models.enums import EventMode, EventStatus, EventType, RegistrationStatus


class EventSessionCreate(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    speaker_name: str | None = Field(default=None, max_length=150)
    speaker_affiliation: str | None = Field(default=None, max_length=150)
    track_name: str | None = Field(default=None, max_length=100)
    session_start: datetime
    session_end: datetime
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_window(self) -> "EventSessionCreate":
        if self.session_end <= self.session_start:
            raise ValueError("session_end must be after session_start")
        return self


class EventSessionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    event_id: UUID
    title: str
    speaker_name: str | None
    speaker_affiliation: str | None
    track_name: str | None
    session_start: datetime
    session_end: datetime
    metadata_: dict[str, Any] = Field(serialization_alias="metadata")


class EventCreate(BaseModel):
    college_id: UUID
    mou_id: UUID | None = None
    deliverable_id: UUID | None = None
    title: str = Field(min_length=3, max_length=255)
    event_type: EventType
    mode: EventMode
    venue_or_link: str | None = None
    start_at: datetime
    end_at: datetime
    capacity: int | None = Field(default=None, gt=0)
    status: EventStatus = EventStatus.PLANNED
    organizer_id: UUID | None = None
    primary_faculty_id: UUID | None = None
    override_blackout: bool = False
    form_schema: list[dict[str, Any]] = Field(default_factory=list)
    sessions: list[EventSessionCreate] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_window(self) -> "EventCreate":
        if self.end_at <= self.start_at:
            raise ValueError("end_at must be after start_at")
        return self


class EventUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=255)
    mode: EventMode | None = None
    venue_or_link: str | None = None
    start_at: datetime | None = None
    end_at: datetime | None = None
    capacity: int | None = Field(default=None, gt=0)
    status: EventStatus | None = None
    form_schema: list[dict[str, Any]] | None = None


class EventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    college_id: UUID
    mou_id: UUID | None
    deliverable_id: UUID | None
    title: str
    event_type: str
    mode: str
    venue_or_link: str | None
    start_at: datetime
    end_at: datetime
    capacity: int | None
    status: str
    organizer_id: UUID
    primary_faculty_id: UUID | None
    form_schema: list[Any]
    feedback_summary: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class EventDetailRead(EventRead):
    sessions: list[EventSessionRead] = Field(default_factory=list)


class EventListResponse(BaseModel):
    items: list[EventRead]
    total: int
    limit: int
    offset: int


class StudentCreate(BaseModel):
    college_id: UUID
    department_id: UUID | None = None
    roll_number: str = Field(min_length=2, max_length=60)
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=30)
    graduation_year: int = Field(ge=2000, le=2100)
    cgpa: Decimal | None = Field(default=None, ge=Decimal("0.00"), le=Decimal("10.00"))
    skills: list[str] = Field(default_factory=list)
    profile_meta: dict[str, Any] = Field(default_factory=dict)


class StudentUpdate(BaseModel):
    department_id: UUID | None = None
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    phone: str | None = Field(default=None, max_length=30)
    graduation_year: int | None = Field(default=None, ge=2000, le=2100)
    cgpa: Decimal | None = Field(default=None, ge=Decimal("0.00"), le=Decimal("10.00"))
    skills: list[str] | None = None
    profile_meta: dict[str, Any] | None = None


class StudentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    college_id: UUID
    department_id: UUID | None
    roll_number: str
    full_name: str
    email: EmailStr
    phone: str | None
    graduation_year: int
    cgpa: Decimal | None
    skills: list[Any]
    profile_meta: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class StudentListResponse(BaseModel):
    items: list[StudentRead]
    total: int
    limit: int
    offset: int


class EngagementRegisterRequest(BaseModel):
    student_id: UUID
    submission_answers: dict[str, Any] = Field(default_factory=dict)


class EngagementAttendanceRequest(BaseModel):
    registration_status: RegistrationStatus = RegistrationStatus.ATTENDED
    assessment_score: Decimal | None = Field(default=None, ge=Decimal("0.00"), le=Decimal("100.00"))


class EngagementFeedbackRequest(BaseModel):
    feedback_rating: int = Field(ge=1, le=5)
    feedback_comment: str | None = None


class EngagementRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    student_id: UUID
    event_id: UUID
    registration_status: str
    attendance_marked_at: datetime | None
    assessment_score: Decimal | None
    feedback_rating: int | None
    feedback_comment: str | None
    submission_answers: dict[str, Any]
    certificate_code: str | None
    created_at: datetime


class CertificateVerifyResponse(BaseModel):
    certificate_code: str
    student_name: str
    college_name: str
    event_title: str
    event_date: datetime
    registration_status: str


class RosterImportJobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    college_id: UUID
    event_id: UUID | None
    uploaded_by: UUID
    celery_task_id: str
    file_url: str
    status: str
    total_rows: int
    success_rows: int
    failed_rows: int
    error_report: list[Any]
    created_at: datetime
    completed_at: datetime | None


class NotificationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    category: str
    title: str
    message: str
    entity_ref: dict[str, Any]
    is_read: bool
    created_at: datetime


class NotificationListResponse(BaseModel):
    items: list[NotificationRead]
    total: int
    unread_count: int
