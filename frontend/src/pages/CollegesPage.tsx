import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Search, Star, Users } from "lucide-react";
import { useState, type FormEvent } from "react";
import { HealthScoreBar, StatusPill } from "../components/Badges";
import { ApiError, apiFetch } from "../lib/api";
import type {
  College,
  Department,
  FollowUpActivity,
  InstitutionalContact,
  MoU,
  PagedResponse,
} from "../types/api";

export function CollegesPage() {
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

  const [contactForm, setContactForm] = useState({
    full_name: "",
    designation: "",
    role_category: "tpo",
    email: "",
    is_primary: true,
  });

  const addContactMutation = useMutation({
    mutationFn: () =>
      apiFetch<InstitutionalContact>(`/colleges/${selectedId}/contacts`, {
        method: "POST",
        body: JSON.stringify(contactForm),
      }),
    onSuccess: () => {
      setContactForm({ full_name: "", designation: "", role_category: "tpo", email: "", is_primary: true });
      void qc.invalidateQueries({ queryKey: ["contacts", selectedId] });
    },
  });

  function handleCreateCollege(e: FormEvent) {
    e.preventDefault();
    createCollegeMutation.mutate();
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-stone-900">Colleges 360° Directory</h1>
          <p className="text-sm text-stone-500">
            Manage partner institutions, departments, primary TPO contacts, MoUs, and activity timelines
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowCreate((v) => !v)}
          className="inline-flex items-center gap-2 rounded-lg bg-teal-700 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-800"
        >
          <Plus className="h-4 w-4" />
          Add College
        </button>
      </div>

      {showCreate && (
        <form
          onSubmit={handleCreateCollege}
          className="grid gap-3 rounded-xl border border-teal-200 bg-white p-5 shadow-2xs sm:grid-cols-4"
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
            placeholder="Code (e.g. IITM-01)"
            value={form.code}
            onChange={(e) => setForm({ ...form, code: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 font-mono text-sm"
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
            placeholder="NAAC Grade (e.g. A++)"
            value={form.naac_grade}
            onChange={(e) => setForm({ ...form, naac_grade: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm"
          />
          <button
            type="submit"
            disabled={createCollegeMutation.isPending}
            className="rounded-lg bg-stone-900 px-4 py-2 text-sm font-medium text-white hover:bg-stone-800"
          >
            {createCollegeMutation.isPending ? "Saving..." : "Save College"}
          </button>
          {createCollegeMutation.error && (
            <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700 sm:col-span-4">
              {createCollegeMutation.error instanceof ApiError
                ? createCollegeMutation.error.message
                : "Failed to save college"}
            </div>
          )}
        </form>
      )}

      {/* Search & Filter */}
      <div className="flex flex-wrap gap-3">
        <div className="relative min-w-[220px] flex-1">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-stone-400" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by college name or code..."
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

      <div className="grid gap-6 lg:grid-cols-5">
        {/* Directory List */}
        <div className="rounded-xl border border-stone-200 bg-white shadow-2xs lg:col-span-2">
          <div className="border-b border-stone-200 px-4 py-3 text-xs font-semibold uppercase tracking-wide text-stone-500">
            Institutions ({collegesResp?.total ?? 0})
          </div>
          {isLoading ? (
            <div className="p-4 text-sm text-stone-500">Loading colleges...</div>
          ) : (
            <div className="divide-y divide-stone-100">
              {collegesResp?.items.map((c) => (
                <button
                  key={c.id}
                  type="button"
                  onClick={() => setSelectedId(c.id)}
                  className={`flex w-full items-center justify-between px-4 py-3 text-left transition hover:bg-stone-50 ${
                    selectedId === c.id ? "bg-teal-50/70" : ""
                  }`}
                >
                  <div>
                    <div className="font-medium text-stone-900">{c.name}</div>
                    <div className="text-xs text-stone-500">
                      <span className="font-mono">{c.code}</span> • {c.city}, {c.state}
                    </div>
                  </div>
                  <div className="flex flex-col items-end gap-1">
                    <StatusPill value={c.tier} />
                    <span className="font-mono text-xs font-semibold text-stone-600">
                      Score: {c.relationship_score}
                    </span>
                  </div>
                </button>
              ))}
            </div>
          )}
        </div>

        {/* College 360° Panel */}
        <div className="rounded-xl border border-stone-200 bg-white p-6 shadow-2xs lg:col-span-3">
          {!selectedCollege ? (
            <div className="flex h-64 items-center justify-center text-sm text-stone-400">
              Select a college on the left to inspect its 360° relationship profile.
            </div>
          ) : (
            <div className="space-y-6">
              <div className="flex flex-wrap items-start justify-between gap-4 border-b border-stone-100 pb-4">
                <div>
                  <h2 className="text-xl font-bold text-stone-900">{selectedCollege.name}</h2>
                  <p className="text-xs text-stone-500">
                    <span className="font-mono">{selectedCollege.code}</span> • {selectedCollege.city},{" "}
                    {selectedCollege.state}, {selectedCollege.country}
                  </p>
                </div>
                <div className="flex flex-col items-end gap-2">
                  <div className="flex gap-2">
                    <StatusPill value={selectedCollege.tier} />
                    <StatusPill value={selectedCollege.status} />
                  </div>
                  <HealthScoreBar score={selectedCollege.relationship_score} />
                </div>
              </div>

              {/* Contacts + Quick Add */}
              <div>
                <h3 className="mb-2 flex items-center gap-2 text-sm font-semibold text-stone-800">
                  <Users className="h-4 w-4 text-teal-700" />
                  Institutional Contacts ({contacts?.total ?? 0})
                </h3>
                <div className="space-y-2">
                  {contacts?.items.map((ct) => (
                    <div
                      key={ct.id}
                      className="flex items-center justify-between rounded-lg border border-stone-100 bg-stone-50 px-3 py-2 text-xs"
                    >
                      <div>
                        <span className="font-semibold text-stone-900">{ct.full_name}</span> • {ct.designation}
                        <div className="text-stone-500">{ct.email}</div>
                      </div>
                      <div className="flex items-center gap-2">
                        {ct.is_primary && (
                          <span className="inline-flex items-center gap-1 rounded bg-amber-100 px-2 py-0.5 font-medium text-amber-800">
                            <Star className="h-3 w-3 fill-amber-500 text-amber-500" />
                            Primary
                          </span>
                        )}
                        <StatusPill value={ct.role_category} />
                      </div>
                    </div>
                  ))}
                </div>

                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    addContactMutation.mutate();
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
                  <button
                    type="submit"
                    disabled={addContactMutation.isPending}
                    className="rounded bg-teal-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-teal-800 disabled:opacity-60"
                  >
                    {addContactMutation.isPending ? "Adding..." : "+ Add Primary"}
                  </button>
                </form>
                {addContactMutation.error && (
                  <div className="mt-2 rounded border border-rose-200 bg-rose-50 px-2.5 py-1.5 text-xs text-rose-700">
                    {addContactMutation.error instanceof ApiError
                      ? addContactMutation.error.message
                      : "Failed to add contact"}
                  </div>
                )}
              </div>

              {/* Departments, MoUs, Timeline */}
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <h4 className="mb-2 text-xs font-semibold uppercase tracking-wide text-stone-500">
                    Departments ({departments?.length ?? 0})
                  </h4>
                  <ul className="space-y-1 text-xs text-stone-700">
                    {departments?.map((d) => (
                      <li key={d.id} className="rounded bg-stone-50 px-2.5 py-1.5">
                        {d.name} {d.student_strength ? `(${d.student_strength} students)` : ""}
                      </li>
                    ))}
                  </ul>
                </div>
                <div>
                  <h4 className="mb-2 text-xs font-semibold uppercase tracking-wide text-stone-500">
                    MoUs ({collegeMous?.total ?? 0}) & Activities ({collegeActivities?.total ?? 0})
                  </h4>
                  <ul className="space-y-1 text-xs text-stone-700">
                    {collegeMous?.items.map((m) => (
                      <li key={m.id} className="flex items-center justify-between rounded bg-stone-50 px-2.5 py-1.5">
                        <span className="truncate font-mono">{m.mou_number}</span>
                        <StatusPill value={m.status} />
                      </li>
                    ))}
                    {collegeActivities?.items.slice(0, 3).map((a) => (
                      <li
                        key={a.id}
                        className="flex items-center justify-between rounded bg-teal-50/50 px-2.5 py-1.5"
                      >
                        <span className="truncate">{a.subject}</span>
                        <StatusPill value={a.status} />
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
