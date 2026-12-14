"""Territorial region_scope enforcement helpers for multi-region CRM isolation."""

from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.college import College
from app.models.enums import UserRole
from app.models.user import User
from app.services.crud_helpers import get_active_or_404

UNRESTRICTED_SCOPES = frozenset({"", "all", "global", "national"})

REGION_STATE_MAP: dict[str, frozenset[str]] = {
    "south": frozenset(
        {
            "tamil nadu",
            "karnataka",
            "kerala",
            "andhra pradesh",
            "telangana",
            "puducherry",
            "tn",
            "ka",
            "kl",
            "ap",
            "ts",
        }
    ),
    "north": frozenset(
        {
            "delhi",
            "new delhi",
            "uttar pradesh",
            "punjab",
            "haryana",
            "rajasthan",
            "himachal pradesh",
            "uttarakhand",
            "jammu and kashmir",
            "chandigarh",
            "dl",
            "up",
            "pb",
            "hr",
            "rj",
        }
    ),
    "west": frozenset({"maharashtra", "gujarat", "goa", "mh", "gj", "ga"}),
    "east": frozenset({"west bengal", "odisha", "bihar", "jharkhand", "wb", "od", "br", "jh"}),
    "central": frozenset({"madhya pradesh", "chhattisgarh", "mp", "cg"}),
    "northeast": frozenset(
        {
            "assam",
            "meghalaya",
            "manipur",
            "tripura",
            "nagaland",
            "mizoram",
            "arunachal pradesh",
            "sikkim",
        }
    ),
}


def user_has_unrestricted_scope(user: User) -> bool:
    """Admins and national/unassigned-scope users can access all territories."""
    if user.role == UserRole.ADMIN.value:
        return True
    if user.region_scope is None:
        return True
    return user.region_scope.strip().lower() in UNRESTRICTED_SCOPES


def scope_cache_key(user: User) -> str:
    """Return normalized cache namespace segment for a user's territorial visibility."""
    if user_has_unrestricted_scope(user):
        return "all"
    assert user.region_scope is not None
    return user.region_scope.strip().lower().replace(" ", "_")


def is_college_fields_in_scope(
    user: User,
    *,
    city: str,
    state: str,
    country: str,
    accreditation_meta: dict[str, Any] | None = None,
) -> bool:
    """Evaluate whether a college's region metadata or geography matches user.region_scope."""
    if user_has_unrestricted_scope(user):
        return True
    assert user.region_scope is not None
    scope = user.region_scope.strip().lower()

    meta_region = (accreditation_meta or {}).get("region")
    if isinstance(meta_region, str) and meta_region.strip():
        return meta_region.strip().lower() == scope

    norm_state = state.strip().lower()
    if scope in (norm_state, city.strip().lower(), country.strip().lower()):
        return True

    mapped_states = REGION_STATE_MAP.get(scope)
    if mapped_states is not None:
        return norm_state in mapped_states
    return False


def is_college_in_scope(user: User, college: College) -> bool:
    """Return True if the user's region_scope permits access to this College."""
    return is_college_fields_in_scope(
        user,
        city=college.city,
        state=college.state,
        country=college.country,
        accreditation_meta=college.accreditation_meta,
    )


async def get_scoped_college_ids(db: AsyncSession, user: User) -> list[UUID] | None:
    """Return allowed active College IDs for scoped users, or None when unrestricted."""
    if user_has_unrestricted_scope(user):
        return None
    colleges = (
        await db.execute(select(College).where(College.deleted_at.is_(None)))
    ).scalars().all()
    return [c.id for c in colleges if is_college_in_scope(user, c)]


async def assert_college_in_scope(db: AsyncSession, user: User, college_id: UUID) -> College:
    """Fetch active College and raise 403 if outside the user's region_scope."""
    college = await get_active_or_404(db, College, college_id, "College not found")
    if not is_college_in_scope(user, college):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"College is outside your assigned region scope ({user.region_scope})",
        )
    return college


def assert_college_payload_in_scope(
    user: User,
    *,
    city: str,
    state: str,
    country: str,
    accreditation_meta: dict[str, Any] | None = None,
) -> None:
    """Ensure a scoped user cannot create or move a college outside their assigned region."""
    if not is_college_fields_in_scope(
        user,
        city=city,
        state=state,
        country=country,
        accreditation_meta=accreditation_meta,
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Target college location is outside your assigned region scope ({user.region_scope})",
        )
