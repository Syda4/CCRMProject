import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, ShieldCheck, Users } from "lucide-react";
import { useState, type FormEvent } from "react";
import { StatusPill } from "../components/Badges";
import { useAuth } from "../context/AuthContext";
import { ApiError, apiFetch } from "../lib/api";
import { hasPermission } from "../lib/permissions";
import type { AuditLogItem, PagedResponse, User } from "../types/api";

export function AdminPage() {
  const { user } = useAuth();
  const canListUsers = hasPermission(user?.role, "users:list");
  const canManageUsers = hasPermission(user?.role, "users:manage");
  const canReadAudit = hasPermission(user?.role, "audit:read");
  const qc = useQueryClient();

  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({
    email: "",
    full_name: "",
    password: "",
    role: "coordinator",
    region_scope: "South",
  });
  const [auditEntityFilter, setAuditEntityFilter] = useState("");
  const [auditActionFilter, setAuditActionFilter] = useState("");

  const { data: usersResp } = useQuery({
    queryKey: ["users"],
    enabled: canListUsers,
    queryFn: () => apiFetch<PagedResponse<User>>("/users?limit=100"),
  });

  const { data: auditResp } = useQuery({
    queryKey: ["audit-logs", auditEntityFilter, auditActionFilter],
    enabled: canReadAudit,
    queryFn: () => {
      const params = new URLSearchParams();
      if (auditEntityFilter.trim()) params.set("entity_type", auditEntityFilter.trim());
      if (auditActionFilter) params.set("action", auditActionFilter);
      params.set("limit", "40");
      return apiFetch<PagedResponse<AuditLogItem>>(`/audit-logs?${params.toString()}`);
    },
  });

  const registerUserMutation = useMutation({
    mutationFn: () =>
      apiFetch<User>("/auth/register", {
        method: "POST",
        body: JSON.stringify({
          email: form.email,
          full_name: form.full_name,
          password: form.password,
          role: form.role,
          region_scope: form.region_scope.trim() || null,
        }),
      }),
    onSuccess: () => {
      setShowCreate(false);
      setForm({ email: "", full_name: "", password: "", role: "coordinator", region_scope: "South" });
      void qc.invalidateQueries({ queryKey: ["users"] });
      void qc.invalidateQueries({ queryKey: ["audit-logs"] });
    },
  });

  const updateUserMutation = useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: Record<string, unknown> }) =>
      apiFetch<User>(`/users/${id}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["users"] });
      void qc.invalidateQueries({ queryKey: ["audit-logs"] });
    },
  });

  if (!canListUsers && !canReadAudit) {
    return (
      <div className="rounded-xl border border-amber-200 bg-amber-50 p-6 text-sm text-amber-900">
        Access restricted. Partnership Manager or Admin permissions are required to view team governance.
      </div>
    );
  }

  const activeError = registerUserMutation.error ?? updateUserMutation.error;

  function handleRegister(e: FormEvent) {
    e.preventDefault();
    registerUserMutation.mutate();
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-stone-200 pb-5">
        <div>
          <h1 className="text-3xl font-bold text-stone-900">Team Governance</h1>
          <p className="mt-1 text-sm text-stone-600">
            Account roles, territorial scope assignments, and change audit records
          </p>
        </div>
        {canManageUsers && (
          <button
            type="button"
            onClick={() => setShowCreate((v) => !v)}
            className="inline-flex items-center gap-2 rounded-lg bg-teal-700 px-4 py-2 text-sm font-semibold text-white transition-colors duration-150 hover:bg-teal-800"
          >
            <Plus className="h-4 w-4" />
            Register User
          </button>
        )}
      </div>

      {canManageUsers && showCreate && (
        <form
          onSubmit={handleRegister}
          className="grid gap-3 rounded-xl border border-stone-200 bg-white p-5 shadow-2xs sm:grid-cols-5"
        >
          <input
            required
            type="email"
            placeholder="Email"
            value={form.email}
            onChange={(e) => setForm({ ...form, email: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm"
          />
          <input
            required
            minLength={2}
            placeholder="Full Name"
            value={form.full_name}
            onChange={(e) => setForm({ ...form, full_name: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm"
          />
          <input
            required
            minLength={8}
            type="password"
            placeholder="Minimum 8 characters"
            value={form.password}
            onChange={(e) => setForm({ ...form, password: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm"
          />
          <select
            value={form.role}
            onChange={(e) => setForm({ ...form, role: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm"
          >
            <option value="admin">Admin</option>
            <option value="partnership_manager">Partnership Manager</option>
            <option value="coordinator">Coordinator</option>
            <option value="viewer">Viewer</option>
          </select>
          <div className="flex gap-2">
            <input
              placeholder="Region scope"
              value={form.region_scope}
              onChange={(e) => setForm({ ...form, region_scope: e.target.value })}
              className="min-w-0 flex-1 rounded-lg border border-stone-300 px-3 py-2 text-sm"
            />
            <button
              type="submit"
              disabled={registerUserMutation.isPending}
              className="rounded-lg bg-teal-700 px-3 py-2 text-sm font-semibold text-white hover:bg-teal-800"
            >
              Add
            </button>
          </div>
        </form>
      )}

      {activeError && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-800">
          {activeError instanceof ApiError ? activeError.message : "Operation failed"}
        </div>
      )}

      {/* Users Directory */}
      {canListUsers && (
        <div className="rounded-2xl border border-stone-200 bg-white shadow-2xs">
          <div className="flex items-center justify-between border-b border-stone-200 px-4 py-3 text-xs font-semibold uppercase tracking-wide text-stone-600">
            <span className="flex items-center gap-2">
              <Users className="h-4 w-4 text-teal-700" />
              Team Members
            </span>
            <span className="font-mono">{usersResp?.total ?? 0} total</span>
          </div>
          <div className="divide-y divide-stone-100">
            {usersResp?.items.map((u) => (
              <div key={u.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3.5 text-xs">
                <div>
                  <div className="text-sm font-semibold text-stone-900">{u.full_name}</div>
                  <div className="text-stone-600">
                    {u.email}, scope <span className="font-mono">{u.region_scope || "National"}</span>
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-3">
                  <StatusPill value={u.role} />
                  <span
                    className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                      u.is_active ? "bg-emerald-50 text-emerald-900" : "bg-rose-50 text-rose-900"
                    }`}
                  >
                    {u.is_active ? "active" : "inactive"}
                  </span>
                  {canManageUsers && (
                    <>
                      <select
                        value={u.role}
                        onChange={(e) =>
                          updateUserMutation.mutate({ id: u.id, payload: { role: e.target.value } })
                        }
                        className="rounded border border-stone-300 bg-white px-2 py-1 text-xs"
                      >
                        <option value="admin">admin</option>
                        <option value="partnership_manager">partnership_manager</option>
                        <option value="coordinator">coordinator</option>
                        <option value="viewer">viewer</option>
                      </select>
                      <button
                        type="button"
                        onClick={() =>
                          updateUserMutation.mutate({ id: u.id, payload: { is_active: !u.is_active } })
                        }
                        className="text-xs font-medium text-stone-700 underline-offset-4 hover:text-stone-950 hover:underline"
                      >
                        {u.is_active ? "Deactivate" : "Activate"}
                      </button>
                    </>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Immutable Audit Trail */}
      {canReadAudit && (
        <div className="rounded-2xl border border-stone-200 bg-white p-6 shadow-2xs">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <h2 className="flex items-center gap-2 text-lg font-semibold text-stone-900">
              <ShieldCheck className="h-4 w-4 text-teal-700" />
              Audit History
            </h2>
            <div className="flex items-center gap-2">
              <span className="mr-2 font-mono text-xs text-stone-600">{auditResp?.total ?? 0} entries</span>
              <input
                placeholder="Filter entity type"
                value={auditEntityFilter}
                onChange={(e) => setAuditEntityFilter(e.target.value)}
                className="rounded-lg border border-stone-300 px-3 py-1.5 text-xs"
              />
              <select
                value={auditActionFilter}
                onChange={(e) => setAuditActionFilter(e.target.value)}
                className="rounded-lg border border-stone-300 bg-white px-3 py-1.5 text-xs"
              >
                <option value="">All Actions</option>
                <option value="CREATE">CREATE</option>
                <option value="UPDATE">UPDATE</option>
                <option value="STATUS_CHANGE">STATUS_CHANGE</option>
                <option value="DELETE">DELETE</option>
              </select>
            </div>
          </div>

          <div className="divide-y divide-stone-100 text-xs">
            {auditResp?.items.map((log) => (
              <div key={log.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                <div>
                  <span className="font-mono font-semibold text-stone-900">{log.entity_type}</span>{" "}
                  <span className="font-mono text-stone-600">{log.entity_id.slice(0, 8)}</span>{" "}
                  <span className="text-stone-700">{JSON.stringify(log.diff_payload).slice(0, 120)}</span>
                </div>
                <div className="flex items-center gap-3">
                  <StatusPill value={log.action} />
                  <span className="font-mono text-[11px] text-stone-600">
                    {new Date(log.created_at).toLocaleString()}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
