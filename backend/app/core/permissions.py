"""Central RBAC permission matrix aligned with the CCRM User.has_permission contract."""

from app.models.enums import UserRole

_READ_PERMISSIONS = frozenset(
    {
        "colleges:read",
        "mous:read",
        "enquiries:read",
        "activities:read",
        "events:read",
        "students:read",
        "engagements:read",
        "rosters:read",
        "dashboard:read",
        "notifications:read_own",
    }
)

_COORDINATOR_PERMISSIONS = _READ_PERMISSIONS | frozenset(
    {
        "departments:write",
        "contacts:write",
        "deliverables:progress",
        "enquiries:write",
        "enquiries:convert_event",
        "activities:write",
        "events:write",
        "students:write",
        "engagements:write",
        "engagements:feedback",
        "engagements:certificate",
        "rosters:import",
    }
)

_PARTNERSHIP_MANAGER_PERMISSIONS = _COORDINATOR_PERMISSIONS | frozenset(
    {
        "users:list",
        "colleges:write",
        "contacts:manage_primary",
        "mous:write",
        "enquiries:convert_mou",
        "enquiries:close",
    }
)

_ADMIN_PERMISSIONS = _PARTNERSHIP_MANAGER_PERMISSIONS | frozenset(
    {
        "users:manage",
        "audit:read",
        "colleges:delete",
        "contacts:delete",
        "mous:delete",
        "enquiries:delete",
        "activities:delete",
        "events:delete",
        "students:delete",
    }
)

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    UserRole.ADMIN.value: _ADMIN_PERMISSIONS,
    UserRole.PARTNERSHIP_MANAGER.value: _PARTNERSHIP_MANAGER_PERMISSIONS,
    UserRole.COORDINATOR.value: _COORDINATOR_PERMISSIONS,
    UserRole.VIEWER.value: _READ_PERMISSIONS,
}


def has_role_permission(role: str, action: str) -> bool:
    """Return True if the given role grants the requested capability string."""
    return action in ROLE_PERMISSIONS.get(role, frozenset())
