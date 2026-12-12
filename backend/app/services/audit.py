"""Shared audit logging helper writing immutable diffs to audit_logs."""

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import AuditAction
from app.models.user import AuditLog


async def record_audit_log(
    db: AsyncSession,
    *,
    actor_id: uuid.UUID | None,
    entity_type: str,
    entity_id: uuid.UUID,
    action: AuditAction,
    diff_payload: dict[str, Any],
    ip_address: str | None = None,
) -> AuditLog:
    """Append an immutable audit log entry within the active DB transaction."""
    entry = AuditLog(
        actor_id=actor_id,
        entity_type=entity_type,
        entity_id=entity_id,
        action=action.value,
        diff_payload=diff_payload,
        ip_address=ip_address,
    )
    db.add(entry)
    return entry
