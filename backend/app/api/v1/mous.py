"""MoUs and MoU Deliverables REST endpoints."""

from datetime import date, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user, require_permission
from app.core.scope import assert_college_in_scope, get_scoped_college_ids
from app.models.college import College
from app.models.enums import AuditAction, MoUStatus, MoUType
from app.models.mou import MoU, MoUDeliverable
from app.models.user import User
from app.schemas.mou import (
    MoUCreate,
    MoUDeliverableCreate,
    MoUDeliverableProgressUpdate,
    MoUDeliverableRead,
    MoUDetailRead,
    MoUListResponse,
    MoURead,
    MoURenewRequest,
    MoUUpdate,
)
from app.services.audit import record_audit_log
from app.services.crud_helpers import (
    apply_updates_and_diff,
    check_and_bump_version,
    get_active_or_404,
    json_safe_value,
)
from app.services.mou import sync_deliverable_status, validate_mou_transition
from app.services.signals import compute_mou_muq

router = APIRouter(prefix="/mous", tags=["mous"])


def _serialize_mou(mou: MoU, deliverables: list[MoUDeliverable]) -> MoURead:
    data = MoURead.model_validate(mou).model_dump()
    data.update(compute_mou_muq(mou, deliverables))
    return MoURead(**data)


def _build_mou_detail(mou: MoU, deliverables: list[MoUDeliverable]) -> MoUDetailRead:
    """Serialize an MoU and explicit deliverables without triggering lazy ORM relationship loads."""
    base = _serialize_mou(mou, deliverables).model_dump()
    return MoUDetailRead(
        **base,
        deliverables=[MoUDeliverableRead.model_validate(d) for d in deliverables],
    )


@router.get("", response_model=MoUListResponse)
async def list_mous(
    db: Annotated[AsyncSession, Depends(get_db)],
    _user: Annotated[User, Depends(get_current_user)],
    college_id: UUID | None = Query(default=None),
    mou_status: MoUStatus | None = Query(default=None, alias="status"),
    mou_type: MoUType | None = Query(default=None),
    expiring_within_days: int | None = Query(default=None, ge=0, le=365),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> MoUListResponse:
    """List active MoUs with college, status, type, and expiry-window filters."""
    allowed_ids = await get_scoped_college_ids(db, _user)
    if allowed_ids is not None and not allowed_ids:
        return MoUListResponse(items=[], total=0, limit=limit, offset=offset)

    filters = [MoU.deleted_at.is_(None)]
    if allowed_ids is not None:
        filters.append(MoU.college_id.in_(allowed_ids))
    if college_id is not None:
        filters.append(MoU.college_id == college_id)
    if mou_status is not None:
        filters.append(MoU.status == mou_status.value)
    if mou_type is not None:
        filters.append(MoU.mou_type == mou_type.value)
    if expiring_within_days is not None:
        cutoff = date.today() + timedelta(days=expiring_within_days)
        filters.append(MoU.expiry_date <= cutoff)
        filters.append(MoU.status.in_([MoUStatus.ACTIVE.value, MoUStatus.EXPIRING_SOON.value]))

    total = (await db.execute(select(func.count()).select_from(MoU).where(*filters))).scalar_one()
    rows = (
        await db.execute(select(MoU).where(*filters).order_by(MoU.expiry_date.asc()).limit(limit).offset(offset))
    ).scalars().all()

    deliv_by_mou: dict[UUID, list[MoUDeliverable]] = {}
    if rows:
        mou_ids = [m.id for m in rows]
        all_delivs = (
            await db.execute(select(MoUDeliverable).where(MoUDeliverable.mou_id.in_(mou_ids)))
        ).scalars().all()
        for d in all_delivs:
            deliv_by_mou.setdefault(d.mou_id, []).append(d)

    return MoUListResponse(
        items=[_serialize_mou(m, deliv_by_mou.get(m.id, [])) for m in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=MoUDetailRead, status_code=status.HTTP_201_CREATED)
async def create_mou(
    payload: MoUCreate,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[User, Depends(require_permission("mous:write"))],
) -> MoUDetailRead:
    """Create a new MoU and optional deliverables for an active partner college."""
    await assert_college_in_scope(db, actor, payload.college_id)

    dup = await db.execute(select(MoU).where(MoU.mou_number == payload.mou_number))
    if dup.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"MoU number '{payload.mou_number}' already exists",
        )

    mou = MoU(
        college_id=payload.college_id,
        mou_number=payload.mou_number,
        title=payload.title,
        mou_type=payload.mou_type.value,
        status=payload.status.value,
        signed_date=payload.signed_date,
        effective_date=payload.effective_date,
        expiry_date=payload.expiry_date,
        auto_renew=payload.auto_renew,
        notice_period_days=payload.notice_period_days,
        document_url=payload.document_url,
        terms_metadata=payload.terms_metadata,
        owner_id=payload.owner_id or actor.id,
    )
    db.add(mou)
    await db.flush()

    created_deliverables: list[MoUDeliverable] = []
    for item in payload.deliverables:
        deliverable = MoUDeliverable(
            mou_id=mou.id,
            title=item.title,
            deliverable_type=item.deliverable_type.value,
            target_count=item.target_count,
            due_date=item.due_date,
        )
        db.add(deliverable)
        created_deliverables.append(deliverable)
    await db.flush()

    await record_audit_log(
        db,
        actor_id=actor.id,
        entity_type="mou",
        entity_id=mou.id,
        action=AuditAction.CREATE,
        diff_payload={
            "after": json_safe_value(
                {
                    "mou_number": mou.mou_number,
                    "college_id": mou.college_id,
                    "status": mou.status,
                    "deliverable_count": len(created_deliverables),
                }
            )
        },
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await db.refresh(mou)

    return _build_mou_detail(mou, created_deliverables)


@router.get("/{mou_id}", response_model=MoUDetailRead)
async def get_mou(
    mou_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
) -> MoUDetailRead:
    """Retrieve a single MoU along with its deliverables."""
    mou = await get_active_or_404(db, MoU, mou_id, "MoU not found")
    await assert_college_in_scope(db, user, mou.college_id)
    deliverables = (
        await db.execute(select(MoUDeliverable).where(MoUDeliverable.mou_id == mou_id))
    ).scalars().all()
    return _build_mou_detail(mou, list(deliverables))


@router.patch("/{mou_id}", response_model=MoURead)
async def update_mou(
    mou_id: UUID,
    payload: MoUUpdate,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[User, Depends(require_permission("mous:write"))],
) -> MoU:
    """Update MoU fields or transition status using optimistic version locking."""
    mou = await get_active_or_404(db, MoU, mou_id, "MoU not found")
    await assert_college_in_scope(db, actor, mou.college_id)
    if mou.version != payload.version:
        check_and_bump_version(mou, payload.version)

    updates = payload.model_dump(exclude_unset=True, exclude={"version"})
    if "status" in updates and updates["status"] is not None:
        validate_mou_transition(mou.status, updates["status"].value)

    new_effective = updates.get("effective_date", mou.effective_date)
    new_expiry = updates.get("expiry_date", mou.expiry_date)
    if new_expiry < new_effective:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="expiry_date must be greater than or equal to effective_date",
        )

    check_and_bump_version(mou, payload.version)
    before, after = apply_updates_and_diff(mou, updates)
    if after:
        action = AuditAction.STATUS_CHANGE if "status" in after else AuditAction.UPDATE
        await record_audit_log(
            db,
            actor_id=actor.id,
            entity_type="mou",
            entity_id=mou.id,
            action=action,
            diff_payload={"before": before, "after": after},
            ip_address=request.client.host if request.client else None,
        )
    await db.commit()
    await db.refresh(mou)
    return mou


@router.post("/{mou_id}/renew", response_model=MoUDetailRead, status_code=status.HTTP_201_CREATED)
async def renew_mou(
    mou_id: UUID,
    payload: MoURenewRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[User, Depends(require_permission("mous:write"))],
) -> MoUDetailRead:
    """Renew an MoU by marking the parent 'renewed' and creating a linked child MoU."""
    parent = await get_active_or_404(db, MoU, mou_id, "MoU not found")
    await assert_college_in_scope(db, actor, parent.college_id)
    if parent.version != payload.version:
        check_and_bump_version(parent, payload.version)
    validate_mou_transition(parent.status, MoUStatus.RENEWED.value)

    dup = await db.execute(select(MoU).where(MoU.mou_number == payload.new_mou_number))
    if dup.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"MoU number '{payload.new_mou_number}' already exists",
        )

    check_and_bump_version(parent, payload.version)

    old_status = parent.status
    parent.status = MoUStatus.RENEWED.value

    child = MoU(
        college_id=parent.college_id,
        parent_mou_id=parent.id,
        mou_number=payload.new_mou_number,
        title=payload.title or f"{parent.title} (Renewal)",
        mou_type=parent.mou_type,
        status=MoUStatus.ACTIVE.value,
        signed_date=payload.signed_date,
        effective_date=payload.effective_date,
        expiry_date=payload.expiry_date,
        auto_renew=payload.auto_renew if payload.auto_renew is not None else parent.auto_renew,
        notice_period_days=parent.notice_period_days,
        terms_metadata=payload.terms_metadata if payload.terms_metadata is not None else parent.terms_metadata,
        owner_id=actor.id,
    )
    db.add(child)
    await db.flush()

    created_deliverables: list[MoUDeliverable] = []
    for item in payload.deliverables:
        d = MoUDeliverable(
            mou_id=child.id,
            title=item.title,
            deliverable_type=item.deliverable_type.value,
            target_count=item.target_count,
            due_date=item.due_date,
        )
        db.add(d)
        created_deliverables.append(d)
    await db.flush()

    ip = request.client.host if request.client else None
    await record_audit_log(
        db,
        actor_id=actor.id,
        entity_type="mou",
        entity_id=parent.id,
        action=AuditAction.STATUS_CHANGE,
        diff_payload={"before": {"status": old_status}, "after": {"status": parent.status, "renewed_to": str(child.id)}},
        ip_address=ip,
    )
    await record_audit_log(
        db,
        actor_id=actor.id,
        entity_type="mou",
        entity_id=child.id,
        action=AuditAction.CREATE,
        diff_payload={"after": json_safe_value({"mou_number": child.mou_number, "parent_mou_id": parent.id})},
        ip_address=ip,
    )
    await db.commit()
    await db.refresh(child)

    return _build_mou_detail(child, created_deliverables)


@router.post("/{mou_id}/deliverables", response_model=MoUDeliverableRead, status_code=status.HTTP_201_CREATED)
async def add_deliverable(
    mou_id: UUID,
    payload: MoUDeliverableCreate,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[User, Depends(require_permission("mous:write"))],
) -> MoUDeliverable:
    """Attach a deliverable target to an existing active MoU."""
    mou = await get_active_or_404(db, MoU, mou_id, "MoU not found")
    await assert_college_in_scope(db, actor, mou.college_id)
    deliverable = MoUDeliverable(
        mou_id=mou_id,
        title=payload.title,
        deliverable_type=payload.deliverable_type.value,
        target_count=payload.target_count,
        due_date=payload.due_date,
    )
    db.add(deliverable)
    await db.flush()

    await record_audit_log(
        db,
        actor_id=actor.id,
        entity_type="mou_deliverable",
        entity_id=deliverable.id,
        action=AuditAction.CREATE,
        diff_payload={"after": {"mou_id": str(mou_id), "title": deliverable.title, "target_count": deliverable.target_count}},
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await db.refresh(deliverable)
    return deliverable


@router.patch("/deliverables/{deliverable_id}", response_model=MoUDeliverableRead)
async def update_deliverable_progress(
    deliverable_id: UUID,
    payload: MoUDeliverableProgressUpdate,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[User, Depends(require_permission("deliverables:progress"))],
) -> MoUDeliverable:
    """Record deliverable completion progress and auto-update status."""
    deliverable = await get_active_or_404(db, MoUDeliverable, deliverable_id, "Deliverable not found")
    parent_mou = await get_active_or_404(db, MoU, deliverable.mou_id, "Parent MoU not found")
    await assert_college_in_scope(db, actor, parent_mou.college_id)
    before_count = deliverable.completed_count
    before_status = deliverable.status

    if payload.increment_by is not None:
        deliverable.completed_count += payload.increment_by
    elif payload.completed_count is not None:
        deliverable.completed_count = payload.completed_count

    sync_deliverable_status(deliverable)
    if payload.status is not None:
        deliverable.status = payload.status.value

    await record_audit_log(
        db,
        actor_id=actor.id,
        entity_type="mou_deliverable",
        entity_id=deliverable.id,
        action=AuditAction.UPDATE,
        diff_payload={
            "before": {"completed_count": before_count, "status": before_status},
            "after": {"completed_count": deliverable.completed_count, "status": deliverable.status},
        },
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await db.refresh(deliverable)
    return deliverable


@router.delete("/{mou_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_mou(
    mou_id: UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[User, Depends(require_permission("mous:delete"))],
) -> None:
    """Soft-delete an MoU (admin only)."""
    mou = await get_active_or_404(db, MoU, mou_id, "MoU not found")
    await assert_college_in_scope(db, actor, mou.college_id)
    mou.soft_delete()
    await record_audit_log(
        db,
        actor_id=actor.id,
        entity_type="mou",
        entity_id=mou.id,
        action=AuditAction.DELETE,
        diff_payload={"before": {"mou_number": mou.mou_number, "deleted_at": None}},
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
