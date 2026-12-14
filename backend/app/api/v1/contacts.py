"""Institutional Contacts REST endpoints with single-primary enforcement."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user, require_permission
from app.core.scope import assert_college_in_scope
from app.models.college import College, InstitutionalContact
from app.models.enums import AuditAction, ContactRole, ContactStatus
from app.models.user import User
from app.schemas.college import ContactCreate, ContactListResponse, ContactRead, ContactUpdate
from app.services.audit import record_audit_log
from app.services.crud_helpers import (
    apply_updates_and_diff,
    get_active_or_404,
    json_safe_value,
    verify_department_belongs_to_college,
)

router = APIRouter(tags=["contacts"])


async def _demote_existing_primary(
    db: AsyncSession,
    college_id: UUID,
    exclude_contact_id: UUID | None = None,
) -> None:
    """Clear is_primary on any existing active primary contact for the college."""
    stmt = select(InstitutionalContact).where(
        InstitutionalContact.college_id == college_id,
        InstitutionalContact.is_primary.is_(True),
        InstitutionalContact.deleted_at.is_(None),
    )
    if exclude_contact_id is not None:
        stmt = stmt.where(InstitutionalContact.id != exclude_contact_id)
    for existing in (await db.execute(stmt)).scalars().all():
        existing.is_primary = False


@router.get("/colleges/{college_id}/contacts", response_model=ContactListResponse)
async def list_college_contacts(
    college_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    role_category: ContactRole | None = Query(default=None),
    contact_status: ContactStatus | None = Query(default=None, alias="status"),
) -> ContactListResponse:
    """List active institutional contacts for a college."""
    await assert_college_in_scope(db, user, college_id)
    filters = [
        InstitutionalContact.college_id == college_id,
        InstitutionalContact.deleted_at.is_(None),
    ]
    if role_category is not None:
        filters.append(InstitutionalContact.role_category == role_category.value)
    if contact_status is not None:
        filters.append(InstitutionalContact.status == contact_status.value)

    rows = (
        await db.execute(
            select(InstitutionalContact)
            .where(*filters)
            .order_by(InstitutionalContact.is_primary.desc(), InstitutionalContact.full_name)
        )
    ).scalars().all()
    items = [ContactRead.model_validate(c) for c in rows]
    return ContactListResponse(items=items, total=len(items))


@router.post(
    "/colleges/{college_id}/contacts",
    response_model=ContactRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_college_contact(
    college_id: UUID,
    payload: ContactCreate,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[User, Depends(require_permission("contacts:write"))],
) -> InstitutionalContact:
    """Create an institutional contact for a college, enforcing unique email and single primary."""
    await assert_college_in_scope(db, actor, college_id)
    await verify_department_belongs_to_college(db, college_id, payload.department_id)
    existing = await db.execute(
        select(InstitutionalContact).where(
            InstitutionalContact.college_id == college_id,
            InstitutionalContact.email == payload.email,
            InstitutionalContact.deleted_at.is_(None),
        )
    )
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Active contact with email '{payload.email}' already exists for this college",
        )

    if payload.is_primary:
        await _demote_existing_primary(db, college_id)

    contact = InstitutionalContact(
        college_id=college_id,
        department_id=payload.department_id,
        full_name=payload.full_name,
        designation=payload.designation,
        role_category=payload.role_category.value,
        email=payload.email,
        phone=payload.phone,
        linkedin_url=payload.linkedin_url,
        is_primary=payload.is_primary,
        communication_prefs=payload.communication_prefs,
    )
    db.add(contact)
    await db.flush()

    await record_audit_log(
        db,
        actor_id=actor.id,
        entity_type="institutional_contact",
        entity_id=contact.id,
        action=AuditAction.CREATE,
        diff_payload={
            "after": json_safe_value(
                {"college_id": college_id, "email": contact.email, "is_primary": contact.is_primary}
            )
        },
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await db.refresh(contact)
    return contact


@router.patch("/contacts/{contact_id}", response_model=ContactRead)
async def update_contact(
    contact_id: UUID,
    payload: ContactUpdate,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[User, Depends(require_permission("contacts:write"))],
) -> InstitutionalContact:
    """Update institutional contact details, status, or primary flag."""
    contact = await get_active_or_404(db, InstitutionalContact, contact_id, "Contact not found")
    await assert_college_in_scope(db, actor, contact.college_id)
    updates = payload.model_dump(exclude_unset=True)
    if ("is_primary" in updates or "status" in updates) and not actor.has_permission("contacts:manage_primary"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only partnership managers or admins can change primary contact or contact status",
        )
    if "department_id" in updates:
        await verify_department_belongs_to_college(db, contact.college_id, updates["department_id"])

    if updates.get("email") and updates["email"] != contact.email:
        dup = await db.execute(
            select(InstitutionalContact).where(
                InstitutionalContact.college_id == contact.college_id,
                InstitutionalContact.email == updates["email"],
                InstitutionalContact.deleted_at.is_(None),
                InstitutionalContact.id != contact.id,
            )
        )
        if dup.scalar_one_or_none() is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Another active contact with this email already exists for this college",
            )

    if updates.get("is_primary") is True:
        await _demote_existing_primary(db, contact.college_id, exclude_contact_id=contact.id)

    before, after = apply_updates_and_diff(contact, updates)
    if after:
        await record_audit_log(
            db,
            actor_id=actor.id,
            entity_type="institutional_contact",
            entity_id=contact.id,
            action=AuditAction.UPDATE,
            diff_payload={"before": before, "after": after},
            ip_address=request.client.host if request.client else None,
        )
    await db.commit()
    await db.refresh(contact)
    return contact


@router.delete("/contacts/{contact_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_contact(
    contact_id: UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[User, Depends(require_permission("contacts:delete"))],
) -> None:
    """Soft-delete an institutional contact (admin only)."""
    contact = await get_active_or_404(db, InstitutionalContact, contact_id, "Contact not found")
    await assert_college_in_scope(db, actor, contact.college_id)
    contact.soft_delete()
    contact.is_primary = False
    await record_audit_log(
        db,
        actor_id=actor.id,
        entity_type="institutional_contact",
        entity_id=contact.id,
        action=AuditAction.DELETE,
        diff_payload={"before": {"email": contact.email, "deleted_at": None}},
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
