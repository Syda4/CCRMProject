import type { User } from "../types/api";

export type PermissionAction =
  | "users:list"
  | "users:manage"
  | "audit:read"
  | "colleges:read"
  | "colleges:write"
  | "colleges:delete"
  | "departments:write"
  | "contacts:write"
  | "contacts:manage_primary"
  | "contacts:delete"
  | "mous:read"
  | "mous:write"
  | "mous:delete"
  | "deliverables:progress"
  | "enquiries:read"
  | "enquiries:write"
  | "enquiries:close"
  | "enquiries:convert_mou"
  | "enquiries:convert_event"
  | "enquiries:delete"
  | "activities:read"
  | "activities:write"
  | "activities:delete"
  | "events:read"
  | "events:write"
  | "events:delete"
  | "students:read"
  | "students:write"
  | "students:delete"
  | "engagements:read"
  | "engagements:write"
  | "engagements:feedback"
  | "engagements:certificate"
  | "rosters:read"
  | "rosters:import"
  | "dashboard:read"
  | "notifications:read_own";

const READ_PERMISSIONS: ReadonlySet<PermissionAction> = new Set([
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
]);

const COORDINATOR_PERMISSIONS: ReadonlySet<PermissionAction> = new Set([
  ...READ_PERMISSIONS,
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
]);

const PARTNERSHIP_MANAGER_PERMISSIONS: ReadonlySet<PermissionAction> = new Set([
  ...COORDINATOR_PERMISSIONS,
  "users:list",
  "colleges:write",
  "contacts:manage_primary",
  "mous:write",
  "enquiries:close",
  "enquiries:convert_mou",
]);

const ADMIN_PERMISSIONS: ReadonlySet<PermissionAction> = new Set([
  ...PARTNERSHIP_MANAGER_PERMISSIONS,
  "users:manage",
  "audit:read",
  "colleges:delete",
  "contacts:delete",
  "mous:delete",
  "enquiries:delete",
  "activities:delete",
  "events:delete",
  "students:delete",
]);

const ROLE_PERMISSION_MAP: Record<User["role"], ReadonlySet<PermissionAction>> = {
  admin: ADMIN_PERMISSIONS,
  partnership_manager: PARTNERSHIP_MANAGER_PERMISSIONS,
  coordinator: COORDINATOR_PERMISSIONS,
  viewer: READ_PERMISSIONS,
};

export function hasPermission(role: User["role"] | undefined | null, action: PermissionAction): boolean {
  if (!role) {
    return false;
  }
  return ROLE_PERMISSION_MAP[role]?.has(action) ?? false;
}
