import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Calendar, Plus, Printer, Search, Star, Users } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { HealthScoreBar, StatusPill } from "../components/Badges";
import { useAuth } from "../context/AuthContext";
import { ApiError, apiFetch } from "../lib/api";
import { hasPermission } from "../lib/permissions";
import type {
  CalendarWindow,
  College,
  Department,
  FollowUpActivity,
  InstitutionalContact,
  MoU,
  PagedResponse,
} from "../types/api";

const INITIAL_CONTACT_FORM = {
  full_name: "",
  designation: "",
  role_category: "tpo",
  email: "",
  is_primary: true,
};

export function CollegesPage() {
  const { user } = useAuth();
  const canWriteColleges = hasPermission(user?.role, "colleges:write");
  const canDeleteColleges = hasPermission(user?.role, "colleges:delete");
  const canWriteDepartments = hasPermission(user?.role, "departments:write");
  const canWriteContacts = hasPermission(user?.role, "contacts:write");
  const canManagePrimary = hasPermission(user?.role, "contacts:manage_primary");
  const canDeleteContacts = hasPermission(user?.role, "contacts:delete");
  const canRecomputePulse = hasPermission(user?.role, "activities:write");
  const qc = useQueryClient();

  const [search, setSearch] = useState("");
  const [tierFilter, setTierFilter] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({
    name: "",
    code: "",
    college_type: "engineering",
    tier: "tier_1",
    city: "",
    state: "",
    country: "India",
    naac_grade: "A+",
  });

  const { data: collegesResp, isLoading } = useQuery({
    queryKey: ["colleges", search, tierFilter],
    queryFn: () => {
      const params = new URLSearchParams();
      if (search.trim()) params.set("q", search.trim());
      if (tierFilter) params.set("tier", tierFilter);
      return apiFetch<PagedResponse<College>>(`/colleges?${params.toString()}`);
    },
  });

  const selectedCollege = collegesResp?.items.find((c) => c.id === selectedId) ?? null;

  const { data: departments } = useQuery({
    queryKey: ["departments", selectedId],
    enabled: Boolean(selectedId),
    queryFn: () => apiFetch<Department[]>(`/colleges/${selectedId}/departments`),
  });

  const { data: contacts } = useQuery({
    queryKey: ["contacts", selectedId],
    enabled: Boolean(selectedId),
    queryFn: () => apiFetch<{ items: InstitutionalContact[]; total: number }>(`/colleges/${selectedId}/contacts`),
  });

  const { data: collegeMous } = useQuery({
    queryKey: ["mous", "college", selectedId],
    enabled: Boolean(selectedId),
    queryFn: () => apiFetch<PagedResponse<MoU>>(`/mous?college_id=${selectedId}`),
  });

  const { data: collegeActivities } = useQuery({
    queryKey: ["activities", "college", selectedId],
    enabled: Boolean(selectedId),
    queryFn: () => apiFetch<PagedResponse<FollowUpActivity>>(`/activities?college_id=${selectedId}`),
  });

  const createCollegeMutation = useMutation({
    mutationFn: () =>
      apiFetch<College>("/colleges", {
        method: "POST",
        body: JSON.stringify({
          name: form.name,
          code: form.code,
          college_type: form.college_type,
          tier: form.tier,
          status: "active",
          city: form.city,
          state: form.state,
          country: form.country,
          accreditation_meta: { naac_grade: form.naac_grade },
        }),
      }),
    onSuccess: (created) => {
      setShowCreate(false);
      setSelectedId(created.id);
      setForm({
        name: "",
        code: "",
        college_type: "engineering",
        tier: "tier_1",
        city: "",
        state: "",
        country: "India",
        naac_grade: "A+",
      });
      void qc.invalidateQueries({ queryKey: ["colleges"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  const [contactForm, setContactForm] = useState(INITIAL_CONTACT_FORM);
  const [editingCollege, setEditingCollege] = useState(false);
  const [editCollegeForm, setEditCollegeForm] = useState({
    name: "",
    tier: "tier_1",
    status: "active",
    city: "",
    state: "",
  });
  const [deptForm, setDeptForm] = useState({ name: "", student_strength: "" });
  const [windowForm, setWindowForm] = useState({
    label: "",
    window_type: "exam",
    start_date: new Date().toISOString().slice(0, 10),
    end_date: new Date(Date.now() + 5 * 86400_000).toISOString().slice(0, 10),
  });
  const [editingWindowId, setEditingWindowId] = useState<string | null>(null);
  const [pulseNotice, setPulseNotice] = useState<string | null>(null);

  const recomputePulseMutation = useMutation({
    mutationFn: (collegeId: string) =>
      apiFetch<College>(`/colleges/${collegeId}/recompute-pulse`, { method: "POST" }),
    onSuccess: () => {
      setPulseNotice("Academic pulse recomputed.");
      void qc.invalidateQueries({ queryKey: ["colleges"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  const addWindowMutation = useMutation({
    mutationFn: (collegeId: string) =>
      apiFetch<CalendarWindow>(`/colleges/${collegeId}/calendar-windows`, {
        method: "POST",
        body: JSON.stringify(windowForm),
      }),
    onSuccess: () => {
      setWindowForm((prev) => ({ ...prev, label: "" }));
      void qc.invalidateQueries({ queryKey: ["colleges"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  const updateWindowMutation = useMutation({
    mutationFn: ({ collegeId, windowId }: { collegeId: string; windowId: string }) =>
      apiFetch<CalendarWindow>(`/colleges/${collegeId}/calendar-windows/${windowId}`, {
        method: "PATCH",
        body: JSON.stringify(windowForm),
      }),
    onSuccess: () => {
      setEditingWindowId(null);
      setWindowForm((prev) => ({ ...prev, label: "" }));
      void qc.invalidateQueries({ queryKey: ["colleges"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  const deleteWindowMutation = useMutation({
    mutationFn: ({ collegeId, windowId }: { collegeId: string; windowId: string }) =>
      apiFetch<void>(`/colleges/${collegeId}/calendar-windows/${windowId}`, { method: "DELETE" }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["colleges"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  const updateCollegeMutation = useMutation({
    mutationFn: ({ collegeId, payload }: { collegeId: string; payload: Record<string, unknown> }) =>
      apiFetch<College>(`/colleges/${collegeId}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      setEditingCollege(false);
      void qc.invalidateQueries({ queryKey: ["colleges"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  const deleteCollegeMutation = useMutation({
    mutationFn: (collegeId: string) => apiFetch<void>(`/colleges/${collegeId}`, { method: "DELETE" }),
    onSuccess: () => {
      setSelectedId(null);
      void qc.invalidateQueries({ queryKey: ["colleges"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  const addDepartmentMutation = useMutation({
    mutationFn: ({ collegeId }: { collegeId: string }) =>
      apiFetch<Department>(`/colleges/${collegeId}/departments`, {
        method: "POST",
        body: JSON.stringify({
          name: deptForm.name,
          student_strength: deptForm.student_strength ? Number(deptForm.student_strength) : null,
        }),
      }),
    onSuccess: (_data, vars) => {
      setDeptForm({ name: "", student_strength: "" });
      void qc.invalidateQueries({ queryKey: ["departments", vars.collegeId] });
    },
  });

  const addContactMutation = useMutation({
    mutationFn: ({ collegeId, payload }: { collegeId: string; payload: typeof INITIAL_CONTACT_FORM }) =>
      apiFetch<InstitutionalContact>(`/colleges/${collegeId}/contacts`, {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: (_data, vars) => {
      setContactForm(INITIAL_CONTACT_FORM);
      void qc.invalidateQueries({ queryKey: ["contacts", vars.collegeId] });
    },
  });

  const updateContactMutation = useMutation({
    mutationFn: ({ contactId, payload }: { contactId: string; payload: Record<string, unknown> }) =>
      apiFetch<InstitutionalContact>(`/contacts/${contactId}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["contacts", selectedId] });
    },
  });

  const deleteContactMutation = useMutation({
    mutationFn: (contactId: string) => apiFetch<void>(`/contacts/${contactId}`, { method: "DELETE" }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["contacts", selectedId] });
    },
  });

  const resetContactMutation = addContactMutation.reset;
  useEffect(() => {
    setContactForm(INITIAL_CONTACT_FORM);
    setDeptForm({ name: "", student_strength: "" });
    setEditingCollege(false);
    setEditingWindowId(null);
    setPulseNotice(null);
    resetContactMutation();
  }, [selectedId, resetContactMutation]);

  function handleCreateCollege(e: FormEvent) {
    e.preventDefault();
    createCollegeMutation.mutate();
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-stone-200 pb-5">
        <div>
          <h1 className="text-3xl font-bold text-stone-900">Colleges 360</h1>
          <p className="mt-1 text-sm text-stone-600">
            Partner institutions, academic departments, primary TPO contacts, and relationship timelines
          </p>
        </div>
        {canWriteColleges && (
          <button
            type="button"
            onClick={() => setShowCreate((v) => !v)}
            className="inline-flex items-center gap-2 rounded-lg bg-teal-700 px-4 py-2 text-sm font-semibold text-white transition-colors duration-150 hover:bg-teal-800"
          >
            <Plus className="h-4 w-4" />
            Add College
          </button>
        )}
      </div>

      {canWriteColleges && showCreate && (
        <form
          onSubmit={handleCreateCollege}
          className="grid gap-3 rounded-xl border border-stone-200 bg-white p-5 shadow-2xs sm:grid-cols-4"
        >
          <input
            required
            placeholder="Institution Name"
            value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm sm:col-span-2"
          />
          <input
            required
            placeholder="College Code"
            value={form.code}
            onChange={(e) => setForm({ ...form, code: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm"
          />
          <select
            value={form.tier}
            onChange={(e) => setForm({ ...form, tier: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm"
          >
            <option value="strategic">Strategic</option>
            <option value="tier_1">Tier 1</option>
            <option value="tier_2">Tier 2</option>
            <option value="prospect">Prospect</option>
          </select>
          <input
            required
            placeholder="City"
            value={form.city}
            onChange={(e) => setForm({ ...form, city: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm"
          />
          <input
            required
            placeholder="State"
            value={form.state}
            onChange={(e) => setForm({ ...form, state: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm"
          />
          <input
            required
            placeholder="NAAC Grade"
            value={form.naac_grade}
            onChange={(e) => setForm({ ...form, naac_grade: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm"
          />
          <button
            type="submit"
            disabled={createCollegeMutation.isPending}
            className="rounded-lg bg-teal-700 px-4 py-2 text-sm font-semibold text-white transition-colors duration-150 hover:bg-teal-800 disabled:opacity-60"
          >
            {createCollegeMutation.isPending ? "Saving..." : "Create Account"}
          </button>
          {createCollegeMutation.error && (
            <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800 sm:col-span-4">
              {createCollegeMutation.error instanceof ApiError
                ? createCollegeMutation.error.message
                : "Failed to create college"}
            </div>
          )}
        </form>
      )}

      {/* Filters */}
      <div className="flex flex-wrap gap-3">
        <div className="relative flex-1">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-stone-500" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by college name or code"
            className="w-full rounded-lg border border-stone-300 bg-white py-2 pl-9 pr-3 text-sm"
          />
        </div>
        <select
          value={tierFilter}
          onChange={(e) => setTierFilter(e.target.value)}
          className="rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm"
        >
          <option value="">All Tiers</option>
          <option value="strategic">Strategic</option>
          <option value="tier_1">Tier 1</option>
          <option value="tier_2">Tier 2</option>
          <option value="prospect">Prospect</option>
        </select>
      </div>

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Directory List */}
        <div className="print:hidden rounded-2xl border border-stone-200 bg-white shadow-2xs lg:col-span-5">
          <div className="flex items-center justify-between border-b border-stone-200 px-4 py-3 text-xs font-semibold uppercase tracking-wide text-stone-600">
            <span>Institutions</span>
            <span className="font-mono">{collegesResp?.total ?? 0}</span>
          </div>
          {isLoading ? (
            <div className="p-4 text-sm text-stone-600">Loading colleges...</div>
          ) : (
            <div className="divide-y divide-stone-100">
              {collegesResp?.items.map((c) => (
                <button
                  key={c.id}
                  type="button"
                  onClick={() => setSelectedId(c.id)}
                  className={`flex w-full items-center justify-between px-4 py-3.5 text-left transition-colors duration-150 hover:bg-stone-50 ${
                    selectedId === c.id ? "border-l-4 border-teal-700 bg-stone-50" : ""
                  }`}
                >
                  <div>
                    <div className="font-medium text-stone-900">{c.name}</div>
                    <div className="text-xs text-stone-600">
                      <span className="font-mono">{c.code}</span> in {c.city}, {c.state}
                    </div>
                  </div>
                  <div className="flex flex-col items-end gap-1">
                    <StatusPill value={c.tier} />
                    <span className="font-mono text-xs font-semibold text-stone-700">
                      Health {c.relationship_score}
                    </span>
                  </div>
                </button>
              ))}
            </div>
          )}
        </div>

        {/* College 360 Panel */}
        <div className="rounded-2xl border border-stone-200 bg-white p-6 shadow-2xs lg:col-span-7">
          {!selectedCollege ? (
            <div className="flex h-64 items-center justify-center text-sm text-stone-600">
              Select a college on the left to view its relationship profile.
            </div>
          ) : (
            <div key={selectedCollege.id} className="space-y-6">
              <div className="flex flex-wrap items-start justify-between gap-4 border-b border-stone-100 pb-4">
                <div>
                  <h2 className="text-xl font-bold text-stone-900">{selectedCollege.name}</h2>
                  <p className="text-xs text-stone-600">
                    <span className="font-mono">{selectedCollege.code}</span> in {selectedCollege.city},{" "}
                    {selectedCollege.state}, {selectedCollege.country}
                  </p>
                  {selectedCollege.pulse && (
                    <div className="mt-2 flex flex-wrap items-center gap-2 text-xs">
                      <StatusPill value={selectedCollege.pulse.status} />
                      <span className="font-mono text-stone-700">
                        {selectedCollege.pulse.days_remaining}d pulse window
                      </span>
                      {selectedCollege.pulse.active_blackout && (
                        <span className="rounded bg-sky-50 px-2 py-0.5 text-sky-900">
                          Window {selectedCollege.pulse.active_blackout.label}
                        </span>
                      )}
                    </div>
                  )}
                </div>
                <div className="flex flex-col items-end gap-2">
                  <div className="print:hidden flex flex-wrap items-center justify-end gap-3">
                    <StatusPill value={selectedCollege.tier} />
                    <StatusPill value={selectedCollege.status} />
                    {canRecomputePulse && (
                      <button
                        type="button"
                        onClick={() => recomputePulseMutation.mutate(selectedCollege.id)}
                        className="text-xs font-medium text-teal-800 underline-offset-4 hover:underline"
                      >
                        Recompute pulse
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => window.print()}
                      className="inline-flex items-center gap-1 text-xs font-medium text-stone-700 underline-offset-4 hover:text-stone-950 hover:underline"
                    >
                      <Printer className="h-3.5 w-3.5" />
                      Print dossier
                    </button>
                    {canWriteColleges && (
                      <button
                        type="button"
                        onClick={() => {
                          setEditCollegeForm({
                            name: selectedCollege.name,
                            tier: selectedCollege.tier,
                            status: selectedCollege.status,
                            city: selectedCollege.city,
                            state: selectedCollege.state,
                          });
                          setEditingCollege((v) => !v);
                        }}
                        className="text-xs font-medium text-stone-700 underline-offset-4 hover:text-stone-950 hover:underline"
                      >
                        {editingCollege ? "Close" : "Edit"}
                      </button>
                    )}
                    {canDeleteColleges && (
                      <button
                        type="button"
                        onClick={() => {
                          if (window.confirm(`Delete ${selectedCollege.name}?`)) {
                            deleteCollegeMutation.mutate(selectedCollege.id);
                          }
                        }}
                        className="text-xs font-medium text-rose-700 underline-offset-4 hover:underline"
                      >
                        Delete
                      </button>
                    )}
                  </div>
                  <HealthScoreBar score={selectedCollege.relationship_score} />
                </div>
              </div>

              {pulseNotice && (
                <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-900">
                  {pulseNotice}
                </div>
              )}

              {canWriteColleges && editingCollege && (
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    updateCollegeMutation.mutate({ collegeId: selectedCollege.id, payload: editCollegeForm });
                  }}
                  className="grid gap-2 rounded-lg border border-stone-200 bg-stone-50 p-3 sm:grid-cols-5"
                >
                  <input
                    required
                    value={editCollegeForm.name}
                    onChange={(e) => setEditCollegeForm({ ...editCollegeForm, name: e.target.value })}
                    className="rounded border border-stone-300 bg-white px-2.5 py-1.5 text-xs sm:col-span-2"
                  />
                  <select
                    value={editCollegeForm.tier}
                    onChange={(e) => setEditCollegeForm({ ...editCollegeForm, tier: e.target.value })}
                    className="rounded border border-stone-300 bg-white px-2.5 py-1.5 text-xs"
                  >
                    <option value="strategic">Strategic</option>
                    <option value="tier_1">Tier 1</option>
                    <option value="tier_2">Tier 2</option>
                    <option value="prospect">Prospect</option>
                  </select>
                  <select
                    value={editCollegeForm.status}
                    onChange={(e) => setEditCollegeForm({ ...editCollegeForm, status: e.target.value })}
                    className="rounded border border-stone-300 bg-white px-2.5 py-1.5 text-xs"
                  >
                    <option value="onboarding">Onboarding</option>
                    <option value="active">Active</option>
                    <option value="dormant">Dormant</option>
                    <option value="blacklisted">Blacklisted</option>
                  </select>
                  <button
                    type="submit"
                    disabled={updateCollegeMutation.isPending}
                    className="rounded bg-teal-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-teal-800"
                  >
                    Save
                  </button>
                </form>
              )}

              {/* Contacts */}
              <div>
                <div className="mb-2 flex items-center justify-between">
                  <h3 className="flex items-center gap-2 text-sm font-semibold text-stone-900">
                    <Users className="h-4 w-4 text-teal-700" />
                    Institutional Contacts
                  </h3>
                  <span className="font-mono text-xs text-stone-600">{contacts?.total ?? 0} total</span>
                </div>
                <div className="divide-y divide-stone-100 rounded-lg border border-stone-100">
                  {contacts?.items.map((ct) => (
                    <div
                      key={ct.id}
                      className="flex flex-wrap items-center justify-between gap-2 px-3 py-2.5 text-xs"
                    >
                      <div>
                        <span className="font-semibold text-stone-900">{ct.full_name}</span>, {ct.designation}
                        <div className="text-stone-600">{ct.email}</div>
                      </div>
                      <div className="flex flex-wrap items-center gap-3">
                        {ct.is_primary && (
                          <span className="inline-flex items-center gap-1 rounded bg-amber-50 px-2 py-0.5 font-medium text-amber-900 ring-1 ring-amber-600/20">
                            <Star className="h-3 w-3 fill-amber-500 text-amber-600" />
                            Primary
                          </span>
                        )}
                        <StatusPill value={ct.role_category} />
                        {ct.status !== "active" && <StatusPill value={ct.status} />}
                        {canManagePrimary && !ct.is_primary && ct.status === "active" && (
                          <button
                            type="button"
                            onClick={() =>
                              updateContactMutation.mutate({ contactId: ct.id, payload: { is_primary: true } })
                            }
                            className="text-[11px] font-medium text-teal-800 underline-offset-4 hover:underline"
                          >
                            Make primary
                          </button>
                        )}
                        {canManagePrimary && ct.status === "active" && (
                          <button
                            type="button"
                            onClick={() =>
                              updateContactMutation.mutate({
                                contactId: ct.id,
                                payload: { status: "left_institution", is_primary: false },
                              })
                            }
                            className="text-[11px] text-stone-600 underline-offset-4 hover:text-stone-900 hover:underline"
                          >
                            Mark left
                          </button>
                        )}
                        {canDeleteContacts && (
                          <button
                            type="button"
                            onClick={() => {
                              if (window.confirm(`Delete contact ${ct.full_name}?`)) {
                                deleteContactMutation.mutate(ct.id);
                              }
                            }}
                            className="text-[11px] font-medium text-rose-700 underline-offset-4 hover:underline"
                          >
                            Delete
                          </button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>

                {canWriteContacts && (
                  <form
                    key={`contact-form-${selectedCollege.id}`}
                    onSubmit={(e) => {
                      e.preventDefault();
                      addContactMutation.mutate({
                        collegeId: selectedCollege.id,
                        payload: {
                          ...contactForm,
                          is_primary: canManagePrimary ? contactForm.is_primary : false,
                        },
                      });
                    }}
                    className="mt-3 grid gap-2 sm:grid-cols-4"
                  >
                    <input
                      required
                      placeholder="Contact Name"
                      value={contactForm.full_name}
                      onChange={(e) => setContactForm({ ...contactForm, full_name: e.target.value })}
                      className="rounded border border-stone-300 px-2.5 py-1.5 text-xs"
                    />
                    <input
                      required
                      placeholder="Designation"
                      value={contactForm.designation}
                      onChange={(e) => setContactForm({ ...contactForm, designation: e.target.value })}
                      className="rounded border border-stone-300 px-2.5 py-1.5 text-xs"
                    />
                    <input
                      required
                      type="email"
                      placeholder="Email"
                      value={contactForm.email}
                      onChange={(e) => setContactForm({ ...contactForm, email: e.target.value })}
                      className="rounded border border-stone-300 px-2.5 py-1.5 text-xs"
                    />
                    <div className="flex items-center gap-2">
                      {canManagePrimary && (
                        <label className="flex items-center gap-1 text-[11px] text-stone-700">
                          <input
                            type="checkbox"
                            checked={contactForm.is_primary}
                            onChange={(e) => setContactForm({ ...contactForm, is_primary: e.target.checked })}
                          />
                          Primary
                        </label>
                      )}
                      <button
                        type="submit"
                        disabled={addContactMutation.isPending}
                        className="flex-1 rounded bg-teal-700 px-3 py-1.5 text-xs font-semibold text-white transition-colors duration-150 hover:bg-teal-800 disabled:opacity-60"
                      >
                        {addContactMutation.isPending ? "Adding..." : "Add Contact"}
                      </button>
                    </div>
                  </form>
                )}
                {addContactMutation.error && (
                  <div className="mt-2 rounded border border-rose-200 bg-rose-50 px-2.5 py-1.5 text-xs text-rose-800">
                    {addContactMutation.error instanceof ApiError
                      ? addContactMutation.error.message
                      : "Failed to add contact"}
                  </div>
                )}
              </div>

              {/* Departments, MoUs, Timeline */}
              <div className="grid gap-6 sm:grid-cols-2">
                <div>
                  <div className="mb-2 flex items-center justify-between">
                    <h4 className="text-xs font-semibold uppercase tracking-wide text-stone-600">Departments</h4>
                    <span className="font-mono text-xs text-stone-600">{departments?.length ?? 0}</span>
                  </div>
                  <ul className="space-y-1 text-xs text-stone-800">
                    {departments?.map((d) => (
                      <li key={d.id} className="flex items-center justify-between rounded bg-stone-50 px-2.5 py-1.5">
                        <span>{d.name}</span>
                        {d.student_strength && (
                          <span className="font-mono text-stone-600">{d.student_strength} students</span>
                        )}
                      </li>
                    ))}
                  </ul>
                  {canWriteDepartments && (
                    <form
                      onSubmit={(e) => {
                        e.preventDefault();
                        addDepartmentMutation.mutate({ collegeId: selectedCollege.id });
                      }}
                      className="mt-2 flex gap-1.5"
                    >
                      <input
                        required
                        placeholder="Department name"
                        value={deptForm.name}
                        onChange={(e) => setDeptForm({ ...deptForm, name: e.target.value })}
                        className="min-w-0 flex-1 rounded border border-stone-300 px-2 py-1 text-xs"
                      />
                      <input
                        type="number"
                        min={0}
                        placeholder="Size"
                        value={deptForm.student_strength}
                        onChange={(e) => setDeptForm({ ...deptForm, student_strength: e.target.value })}
                        className="w-16 rounded border border-stone-300 px-2 py-1 text-xs"
                      />
                      <button
                        type="submit"
                        disabled={addDepartmentMutation.isPending}
                        className="text-xs font-semibold text-teal-800 underline-offset-4 hover:underline"
                      >
                        Add
                      </button>
                    </form>
                  )}
                </div>
                <div>
                  <div className="mb-2 flex items-center justify-between">
                    <h4 className="text-xs font-semibold uppercase tracking-wide text-stone-600">
                      MoUs and Activities
                    </h4>
                    <span className="font-mono text-xs text-stone-600">
                      {(collegeMous?.total ?? 0) + (collegeActivities?.total ?? 0)}
                    </span>
                  </div>
                  <ul className="space-y-1 text-xs text-stone-800">
                    {collegeMous?.items.map((m) => (
                      <li key={m.id} className="flex items-center justify-between rounded bg-stone-50 px-2.5 py-1.5">
                        <span className="truncate font-mono">{m.mou_number}</span>
                        <StatusPill value={m.status} />
                      </li>
                    ))}
                    {collegeActivities?.items.slice(0, 3).map((a) => (
                      <li
                        key={a.id}
                        className="flex items-center justify-between rounded bg-stone-50 px-2.5 py-1.5"
                      >
                        <span className="truncate">{a.subject}</span>
                        <StatusPill value={a.status} />
                      </li>
                    ))}
                  </ul>
                </div>
              </div>

              {/* Academic Calendar Windows and Skills */}
              <div className="border-t border-stone-100 pt-5">
                <div className="mb-2 flex items-center justify-between">
                  <h4 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-stone-600">
                    <Calendar className="h-3.5 w-3.5 text-teal-700" />
                    Academic Calendar Windows
                  </h4>
                  <span className="font-mono text-xs text-stone-600">
                    {selectedCollege.accreditation_meta?.calendar_windows?.length ?? 0} scheduled
                  </span>
                </div>
                <div className="space-y-1.5 text-xs">
                  {(selectedCollege.accreditation_meta?.calendar_windows ?? []).map((win) => (
                    <div
                      key={win.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded bg-stone-50 px-3 py-2"
                    >
                      <div>
                        <span className="font-semibold text-stone-900">{win.label}</span>{" "}
                        <span className="font-mono text-stone-600">
                          {win.start_date} to {win.end_date}
                        </span>
                      </div>
                      <div className="flex items-center gap-3">
                        <StatusPill value={win.window_type} />
                        {canWriteDepartments && (
                          <>
                            <button
                              type="button"
                              onClick={() => {
                                setEditingWindowId(win.id);
                                setWindowForm({
                                  label: win.label,
                                  window_type: win.window_type,
                                  start_date: win.start_date,
                                  end_date: win.end_date,
                                });
                              }}
                              className="text-[11px] font-medium text-stone-700 underline-offset-4 hover:underline"
                            >
                              Edit
                            </button>
                            <button
                              type="button"
                              onClick={() => deleteWindowMutation.mutate({ collegeId: selectedCollege.id, windowId: win.id })}
                              className="text-[11px] font-medium text-rose-700 underline-offset-4 hover:underline"
                            >
                              Remove
                            </button>
                          </>
                        )}
                      </div>
                    </div>
                  ))}
                  {!(selectedCollege.accreditation_meta?.calendar_windows?.length) && (
                    <p className="text-xs text-stone-600">No academic blackout or placement windows set.</p>
                  )}
                </div>

                {canWriteDepartments && (
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      if (editingWindowId) {
                        updateWindowMutation.mutate({
                          collegeId: selectedCollege.id,
                          windowId: editingWindowId,
                        });
                      } else {
                        addWindowMutation.mutate(selectedCollege.id);
                      }
                    }}
                    className="print:hidden mt-3 grid gap-2 sm:grid-cols-5"
                  >
                    <input
                      required
                      placeholder="Window label"
                      value={windowForm.label}
                      onChange={(e) => setWindowForm({ ...windowForm, label: e.target.value })}
                      className="rounded border border-stone-300 px-2.5 py-1.5 text-xs sm:col-span-2"
                    />
                    <select
                      value={windowForm.window_type}
                      onChange={(e) => setWindowForm({ ...windowForm, window_type: e.target.value })}
                      className="rounded border border-stone-300 px-2 py-1.5 text-xs"
                    >
                      <option value="exam">Exam Blackout</option>
                      <option value="vacation">Vacation Blackout</option>
                      <option value="placement_season">Placement Season</option>
                      <option value="fest">Campus Fest</option>
                    </select>
                    <input
                      type="date"
                      required
                      value={windowForm.start_date}
                      onChange={(e) => setWindowForm({ ...windowForm, start_date: e.target.value })}
                      className="rounded border border-stone-300 px-2 py-1.5 text-xs"
                    />
                    <div className="flex items-center gap-2">
                      <input
                        type="date"
                        required
                        value={windowForm.end_date}
                        onChange={(e) => setWindowForm({ ...windowForm, end_date: e.target.value })}
                        className="min-w-0 flex-1 rounded border border-stone-300 px-2 py-1.5 text-xs"
                      />
                      <button
                        type="submit"
                        className="text-xs font-semibold text-teal-800 underline-offset-4 hover:underline"
                      >
                        {editingWindowId ? "Save" : "Add"}
                      </button>
                    </div>
                  </form>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
