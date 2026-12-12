"""Pydantic v2 schemas for authentication and user management."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.enums import UserRole


class TokenResponse(BaseModel):
    """Bearer JWT response returned by login."""

    access_token: str
    token_type: str = "bearer"


class UserCreate(BaseModel):
    """Payload for admin-created internal platform users."""

    email: EmailStr
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=8, max_length=128)
    role: UserRole = UserRole.COORDINATOR
    region_scope: str | None = Field(default=None, max_length=100)


class UserUpdate(BaseModel):
    """Partial update payload for user role, scope, or active state."""

    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    role: UserRole | None = None
    region_scope: str | None = Field(default=None, max_length=100)
    is_active: bool | None = None


class UserRead(BaseModel):
    """Serialized user representation."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: EmailStr
    full_name: str
    role: str
    region_scope: str | None
    is_active: bool
    last_login_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class UserListResponse(BaseModel):
    """Paginated list of internal users."""

    items: list[UserRead]
    total: int
    limit: int
    offset: int
