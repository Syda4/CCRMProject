"""Pydantic v2 schemas for MoUs and MoU Deliverables."""

from datetime import date, datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.enums import DeliverableStatus, DeliverableType, MoUStatus, MoUType


class MoUDeliverableCreate(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    deliverable_type: DeliverableType
    target_count: int = Field(gt=0)
    due_date: date | None = None


class MoUDeliverableProgressUpdate(BaseModel):
    increment_by: int | None = Field(default=None, ge=1)
    completed_count: int | None = Field(default=None, ge=0)
    status: DeliverableStatus | None = None


class MoUDeliverableRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    mou_id: UUID
    title: str
    deliverable_type: str
    target_count: int
    completed_count: int
    due_date: date | None
    status: str


class MoUCreate(BaseModel):
    college_id: UUID
    mou_number: str = Field(min_length=3, max_length=60)
    title: str = Field(min_length=3, max_length=255)
    mou_type: MoUType
    status: MoUStatus = MoUStatus.DRAFT
    signed_date: date | None = None
    effective_date: date
    expiry_date: date
    auto_renew: bool = False
    notice_period_days: int = Field(default=30, ge=0)
    document_url: str | None = None
    terms_metadata: dict[str, Any] = Field(default_factory=dict)
    owner_id: UUID | None = None
    deliverables: list[MoUDeliverableCreate] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_dates(self) -> "MoUCreate":
        if self.expiry_date < self.effective_date:
            raise ValueError("expiry_date must be greater than or equal to effective_date")
        return self


class MoUUpdate(BaseModel):
    version: int = Field(ge=1)
    title: str | None = Field(default=None, min_length=3, max_length=255)
    mou_type: MoUType | None = None
    status: MoUStatus | None = None
    signed_date: date | None = None
    effective_date: date | None = None
    expiry_date: date | None = None
    auto_renew: bool | None = None
    notice_period_days: int | None = Field(default=None, ge=0)
    document_url: str | None = None
    terms_metadata: dict[str, Any] | None = None


class MoURenewRequest(BaseModel):
    version: int = Field(ge=1)
    new_mou_number: str = Field(min_length=3, max_length=60)
    title: str | None = Field(default=None, min_length=3, max_length=255)
    signed_date: date | None = None
    effective_date: date
    expiry_date: date
    auto_renew: bool | None = None
    terms_metadata: dict[str, Any] | None = None
    deliverables: list[MoUDeliverableCreate] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_dates(self) -> "MoURenewRequest":
        if self.expiry_date < self.effective_date:
            raise ValueError("expiry_date must be greater than or equal to effective_date")
        return self


class MoURead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    college_id: UUID
    parent_mou_id: UUID | None
    mou_number: str
    title: str
    mou_type: str
    status: str
    signed_date: date | None
    effective_date: date
    expiry_date: date
    auto_renew: bool
    notice_period_days: int
    document_url: str | None
    terms_metadata: dict[str, Any]
    owner_id: UUID
    version: int
    muq_score: int = 0
    muq_classification: str = "not_started"
    execution_pct: int = 0
    elapsed_pct: int = 0
    created_at: datetime
    updated_at: datetime


class MoUDetailRead(MoURead):
    deliverables: list[MoUDeliverableRead] = Field(default_factory=list)


class MoUListResponse(BaseModel):
    items: list[MoURead]
    total: int
    limit: int
    offset: int
