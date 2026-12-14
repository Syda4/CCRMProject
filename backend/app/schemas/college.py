"""Pydantic v2 schemas for Colleges, Departments, and Institutional Contacts."""

from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

from app.models.enums import CollegeStatus, CollegeTier, CollegeType, ContactRole, ContactStatus


class CollegeCreate(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    code: str = Field(min_length=2, max_length=50)
    college_type: CollegeType
    tier: CollegeTier = CollegeTier.PROSPECT
    status: CollegeStatus = CollegeStatus.ONBOARDING
    city: str = Field(min_length=1, max_length=100)
    state: str = Field(min_length=1, max_length=100)
    country: str = Field(min_length=1, max_length=100)
    website: str | None = Field(default=None, max_length=255)
    accreditation_meta: dict[str, Any] = Field(default_factory=dict)
    account_owner_id: UUID | None = None


class CollegeUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=255)
    college_type: CollegeType | None = None
    tier: CollegeTier | None = None
    status: CollegeStatus | None = None
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    country: str | None = Field(default=None, max_length=100)
    website: str | None = Field(default=None, max_length=255)
    accreditation_meta: dict[str, Any] | None = None
    account_owner_id: UUID | None = None


class CollegeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    code: str
    college_type: str
    tier: str
    status: str
    city: str
    state: str
    country: str
    website: str | None
    accreditation_meta: dict[str, Any]
    relationship_score: int
    account_owner_id: UUID
    pulse: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class CalendarWindowCreate(BaseModel):
    label: str = Field(min_length=2, max_length=120)
    window_type: Literal["exam", "vacation", "placement_season", "fest"]
    start_date: date
    end_date: date

    @model_validator(mode="after")
    def validate_dates(self) -> "CalendarWindowCreate":
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date")
        return self


class CalendarWindowUpdate(BaseModel):
    label: str | None = Field(default=None, min_length=2, max_length=120)
    window_type: Literal["exam", "vacation", "placement_season", "fest"] | None = None
    start_date: date | None = None
    end_date: date | None = None


class CalendarWindowRead(BaseModel):
    id: str
    label: str
    window_type: str
    start_date: str
    end_date: str


class CollegeListResponse(BaseModel):
    items: list[CollegeRead]
    total: int
    limit: int
    offset: int


class DepartmentCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    student_strength: int | None = Field(default=None, ge=0)
    metadata: dict[str, Any] = Field(default_factory=dict)


class DepartmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    college_id: UUID
    name: str
    student_strength: int | None
    metadata_: dict[str, Any] = Field(serialization_alias="metadata")


class ContactCreate(BaseModel):
    department_id: UUID | None = None
    full_name: str = Field(min_length=2, max_length=150)
    designation: str = Field(min_length=2, max_length=120)
    role_category: ContactRole
    email: EmailStr
    phone: str | None = Field(default=None, max_length=30)
    linkedin_url: str | None = Field(default=None, max_length=255)
    is_primary: bool = False
    communication_prefs: dict[str, Any] = Field(default_factory=dict)


class ContactUpdate(BaseModel):
    department_id: UUID | None = None
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    designation: str | None = Field(default=None, min_length=2, max_length=120)
    role_category: ContactRole | None = None
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=30)
    linkedin_url: str | None = Field(default=None, max_length=255)
    is_primary: bool | None = None
    communication_prefs: dict[str, Any] | None = None
    status: ContactStatus | None = None


class ContactRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    college_id: UUID
    department_id: UUID | None
    full_name: str
    designation: str
    role_category: str
    email: EmailStr
    phone: str | None
    linkedin_url: str | None
    is_primary: bool
    communication_prefs: dict[str, Any]
    status: str
    created_at: datetime
    updated_at: datetime


class ContactListResponse(BaseModel):
    items: list[ContactRead]
    total: int
