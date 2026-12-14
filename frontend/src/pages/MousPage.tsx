import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useState, type FormEvent } from "react";
import { DeliverableProgressBar, StatusPill } from "../components/Badges";
import { useAuth } from "../context/AuthContext";
import { useUndo } from "../context/UndoContext";
import { ApiError, apiFetch } from "../lib/api";
import { hasPermission } from "../lib/permissions";
import type { College, MoU, MoUDeliverable, PagedResponse } from "../types/api";

export function MousPage() {
  const { user } = useAuth();
  const { showUndo } = useUndo();
  const canWriteMous = hasPermission(user?.role, "mous:write");
  const canDeleteMous = hasPermission(user?.role, "mous:delete");
  const canTrackDeliverables = hasPermission(user?.role, "deliverables:progress");
  const qc = useQueryClient();

  const [statusFilter, setStatusFilter] = useState("");
  const [muqFilter, setMuqFilter] = useState("");
  const [selectedMouId, setSelectedMouId] = useState<string | null>(null);
  const [showCreate, setShowCreate] = useState(false);

  const todayStr = new Date().toISOString().slice(0, 10);
  const nextYearDate = new Date();
  nextYearDate.setFullYear(nextYearDate.getFullYear() + 1);
  const nextYearStr = nextYearDate.toISOString().slice(0, 10);

  const [createForm, setCreateForm] = useState({
    college_id: "",
    mou_number: "",
    title: "",
    mou_type: "training",
    status: "draft",
    effective_date: todayStr,
    expiry_date: nextYearStr,
    deliverable_title: "",
    deliverable_type: "workshop",
    deliverable_target: "2",
  });

  const [deliverableForm, setDeliverableForm] = useState({
    title: "",
    deliverable_type: "workshop",
    target_count: "2",
  });

  const { data: collegesResp } = useQuery({
    queryKey: ["colleges", "dropdown"],
    enabled: canWriteMous && showCreate,
    queryFn: () => apiFetch<PagedResponse<College>>("/colleges?limit=100"),
  });

  const { data: mousResp, isLoading } = useQuery({
    queryKey: ["mous", statusFilter],
    queryFn: () => {
      const qs = statusFilter ? `?status=${statusFilter}` : "";
      return apiFetch<PagedResponse<MoU>>(`/mous${qs}`);
    },
  });

  const { data: selectedDetail } = useQuery({
    queryKey: ["mou-detail", selectedMouId],
    enabled: Boolean(selectedMouId),
    queryFn: () => apiFetch<MoU>(`/mous/${selectedMouId}`),
  });

  const createMouMutation = useMutation({
    mutationFn: () => {
      const deliverables = createForm.deliverable_title.trim()
        ? [
            {
              title: createForm.deliverable_title.trim(),
              deliverable_type: createForm.deliverable_type,
              target_count: Math.max(1, Number(createForm.deliverable_target) || 1),
            },
          ]
        : [];
      return apiFetch<MoU>("/mous", {
        method: "POST",
        body: JSON.stringify({
          college_id: createForm.college_id,
          mou_number: createForm.mou_number,
          title: createForm.title,
          mou_type: createForm.mou_type,
          status: createForm.status,
          effective_date: createForm.effective_date,
          expiry_date: createForm.expiry_date,
          deliverables,
        }),
      });
    },
    onSuccess: (created) => {
      setShowCreate(false);
      setSelectedMouId(created.id);
      setCreateForm((prev) => ({
        ...prev,
        mou_number: "",
        title: "",
        deliverable_title: "",
      }));
      void qc.invalidateQueries({ queryKey: ["mous"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  const transitionMutation = useMutation({
    mutationFn: ({ id, version, status }: { id: string; version: number; status: string; prevStatus?: string }) =>
      apiFetch<MoU>(`/mous/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ version, status }),
      }),
    onSuccess: (updated, vars) => {
      void qc.invalidateQueries({ queryKey: ["mous"] });
      void qc.invalidateQueries({ queryKey: ["mou-detail", selectedMouId] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
      if (vars.prevStatus && vars.prevStatus !== updated.status) {
        const previousStatus = vars.prevStatus;
        showUndo(`MoU status updated to ${updated.status.replaceAll("_", " ")}`, async () => {
          await apiFetch(`/mous/${updated.id}`, {
            method: "PATCH",
            body: JSON.stringify({ version: updated.version, status: previousStatus }),
          });
          void qc.invalidateQueries({ queryKey: ["mous"] });
          void qc.invalidateQueries({ queryKey: ["mou-detail", selectedMouId] });
          void qc.invalidateQueries({ queryKey: ["dashboard"] });
        });
      }
    },
  });

  const renewMutation = useMutation({
    mutationFn: (mou: MoU) => {
      const nextStart = new Date();
      const nextEnd = new Date();
      nextEnd.setFullYear(nextEnd.getFullYear() + 1);
      return apiFetch<MoU>(`/mous/${mou.id}/renew`, {
        method: "POST",
        body: JSON.stringify({
          version: mou.version,
          new_mou_number: `${mou.mou_number}-R${mou.version}`,
          effective_date: nextStart.toISOString().slice(0, 10),
          expiry_date: nextEnd.toISOString().slice(0, 10),
        }),
      });
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["mous"] });
      void qc.invalidateQueries({ queryKey: ["mou-detail", selectedMouId] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  const deleteMouMutation = useMutation({
    mutationFn: (mouId: string) => apiFetch<void>(`/mous/${mouId}`, { method: "DELETE" }),
    onSuccess: () => {
      setSelectedMouId(null);
      void qc.invalidateQueries({ queryKey: ["mous"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  const addDeliverableMutation = useMutation({
    mutationFn: (mouId: string) =>
      apiFetch<MoUDeliverable>(`/mous/${mouId}/deliverables`, {
        method: "POST",
        body: JSON.stringify({
          title: deliverableForm.title,
          deliverable_type: deliverableForm.deliverable_type,
          target_count: Math.max(1, Number(deliverableForm.target_count) || 1),
        }),
      }),
    onSuccess: () => {
      setDeliverableForm({ title: "", deliverable_type: "workshop", target_count: "2" });
      void qc.invalidateQueries({ queryKey: ["mou-detail", selectedMouId] });
      void qc.invalidateQueries({ queryKey: ["mous"] });
    },
  });

  const incrementDeliverableMutation = useMutation({
    mutationFn: (d: MoUDeliverable) =>
      apiFetch<MoUDeliverable>(`/mous/deliverables/${d.id}`, {
        method: "PATCH",
        body: JSON.stringify({ increment_by: 1 }),
      }),
    onSuccess: (updated, prev) => {
      void qc.invalidateQueries({ queryKey: ["mou-detail", selectedMouId] });
      void qc.invalidateQueries({ queryKey: ["mous"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
      showUndo(`Logged deliverable progress on ${updated.title}`, async () => {
        await apiFetch(`/mous/deliverables/${updated.id}`, {
          method: "PATCH",
          body: JSON.stringify({ completed_count: prev.completed_count }),
        });
        void qc.invalidateQueries({ queryKey: ["mou-detail", selectedMouId] });
        void qc.invalidateQueries({ queryKey: ["mous"] });
        void qc.invalidateQueries({ queryKey: ["dashboard"] });
      });
    },
  });

  const visibleMous = (mousResp?.items ?? []).filter(
    (m) => !muqFilter || m.muq_classification === muqFilter
  );

  const activeError =
    createMouMutation.error ??
    transitionMutation.error ??
    renewMutation.error ??
    deleteMouMutation.error ??
    addDeliverableMutation.error ??
    incrementDeliverableMutation.error;

  function handleCreateMou(e: FormEvent) {
    e.preventDefault();
    createMouMutation.mutate();
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-stone-200 pb-5">
        <div>
          <h1 className="text-3xl font-bold text-stone-900">MoU Agreements and MUQ</h1>
          <p className="mt-1 text-sm text-stone-600">
            Contract lifecycle, utilization quotient pacing, and deliverable completion across campuses
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <select
            value={muqFilter}
            onChange={(e) => setMuqFilter(e.target.value)}
            className="rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm"
          >
            <option value="">All MUQ Tiers</option>
            <option value="over_performing">Over Performing</option>
            <option value="on_pulse">On Pulse</option>
            <option value="under_utilized">Under Utilized</option>
            <option value="zombie_mou">Zombie MoU</option>
            <option value="not_started">Not Started</option>
          </select>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm"
          >
            <option value="">All Statuses</option>
            <option value="draft">Draft</option>
            <option value="under_review">Under Review</option>
            <option value="active">Active</option>
            <option value="expiring_soon">Expiring Soon</option>
            <option value="renewed">Renewed</option>
            <option value="expired">Expired</option>
            <option value="terminated">Terminated</option>
          </select>
          {canWriteMous && (
            <button
              type="button"
              onClick={() => setShowCreate((v) => !v)}
              className="inline-flex items-center gap-2 rounded-lg bg-teal-700 px-4 py-2 text-sm font-semibold text-white transition-colors duration-150 hover:bg-teal-800"
            >
              <Plus className="h-4 w-4" />
              New MoU
            </button>
          )}
        </div>
      </div>

      {canWriteMous && showCreate && (
        <form
          onSubmit={handleCreateMou}
          className="grid gap-3 rounded-xl border border-stone-200 bg-white p-5 shadow-2xs sm:grid-cols-4"
        >
          <select
            required
            value={createForm.college_id}
            onChange={(e) => setCreateForm({ ...createForm, college_id: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm sm:col-span-2"
          >
            <option value="">Select partner college</option>
            {collegesResp?.items.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}, {c.code}
              </option>
            ))}
          </select>
          <input
            required
            placeholder="MoU Reference Number"
            value={createForm.mou_number}
            onChange={(e) => setCreateForm({ ...createForm, mou_number: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm"
          />
          <select
            value={createForm.mou_type}
            onChange={(e) => setCreateForm({ ...createForm, mou_type: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm"
          >
            <option value="training">Training</option>
            <option value="placement">Placement</option>
            <option value="academic">Academic</option>
            <option value="research">Research</option>
            <option value="incubation">Incubation</option>
          </select>
          <input
            required
            placeholder="Agreement Title"
            value={createForm.title}
            onChange={(e) => setCreateForm({ ...createForm, title: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm sm:col-span-2"
          />
          <input
            type="date"
            required
            value={createForm.effective_date}
            onChange={(e) => setCreateForm({ ...createForm, effective_date: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm"
          />
          <input
            type="date"
            required
            value={createForm.expiry_date}
            onChange={(e) => setCreateForm({ ...createForm, expiry_date: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm"
          />
          <input
            placeholder="Initial Deliverable Title"
            value={createForm.deliverable_title}
            onChange={(e) => setCreateForm({ ...createForm, deliverable_title: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm sm:col-span-2"
          />
          <select
            value={createForm.deliverable_type}
            onChange={(e) => setCreateForm({ ...createForm, deliverable_type: e.target.value })}
            className="rounded-lg border border-stone-300 px-3 py-2 text-sm"
          >
            <option value="workshop">Workshop</option>
            <option value="internship_seats">Internship Seats</option>
            <option value="fdp">FDP</option>
            <option value="placement_drive">Placement Drive</option>
            <option value="lab_setup">Lab Setup</option>
          </select>
          <button
            type="submit"
            disabled={createMouMutation.isPending}
            className="rounded-lg bg-teal-700 px-4 py-2 text-sm font-semibold text-white transition-colors duration-150 hover:bg-teal-800 disabled:opacity-60"
          >
            {createMouMutation.isPending ? "Creating..." : "Create MoU"}
          </button>
        </form>
      )}

      {activeError && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-800">
          {activeError instanceof ApiError ? activeError.message : "Action failed"}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-12">
        <div className="rounded-2xl border border-stone-200 bg-white shadow-2xs lg:col-span-7">
          <div className="flex items-center justify-between border-b border-stone-200 px-4 py-3 text-xs font-semibold uppercase tracking-wide text-stone-600">
            <span>Agreements</span>
            <span className="font-mono">{visibleMous.length}</span>
          </div>
          {isLoading ? (
            <div className="p-4 text-sm text-stone-600">Loading MoUs...</div>
          ) : (
            <div className="divide-y divide-stone-100">
              {visibleMous.map((m) => (
                <div
                  key={m.id}
                  onClick={() => setSelectedMouId(m.id)}
                  className={`flex cursor-pointer flex-wrap items-center justify-between gap-3 px-4 py-3.5 transition-colors duration-150 hover:bg-stone-50 ${
                    selectedMouId === m.id ? "border-l-4 border-teal-700 bg-stone-50" : ""
                  }`}
                >
                  <div>
                    <div className="font-semibold text-stone-900">{m.title}</div>
                    <div className="text-xs text-stone-600">
                      <span className="font-mono">{m.mou_number}</span>, {m.effective_date} to {m.expiry_date}, v
                      {m.version}
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-3">
                    {m.muq_classification && <StatusPill value={m.muq_classification} />}
                    <StatusPill value={m.status} />
                    {canWriteMous && m.status === "draft" && (
                      <>
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            transitionMutation.mutate({
                              id: m.id,
                              version: m.version,
                              status: "under_review",
                              prevStatus: m.status,
                            });
                          }}
                          className="text-xs font-medium text-stone-700 underline-offset-4 hover:underline"
                        >
                          Send to review
                        </button>
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            transitionMutation.mutate({
                              id: m.id,
                              version: m.version,
                              status: "active",
                              prevStatus: m.status,
                            });
                          }}
                          className="text-xs font-semibold text-teal-800 underline-offset-4 hover:underline"
                        >
                          Activate
                        </button>
                      </>
                    )}
                    {canWriteMous && m.status === "under_review" && (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          transitionMutation.mutate({
                            id: m.id,
                            version: m.version,
                            status: "active",
                            prevStatus: m.status,
                          });
                        }}
                        className="text-xs font-semibold text-teal-800 underline-offset-4 hover:underline"
                      >
                        Activate
                      </button>
                    )}
                    {canWriteMous && (m.status === "active" || m.status === "expiring_soon") && (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          renewMutation.mutate(m);
                        }}
                        className="text-xs font-semibold text-teal-800 underline-offset-4 hover:underline"
                      >
                        Renew
                      </button>
                    )}
                    {canDeleteMous && (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          if (window.confirm(`Delete MoU ${m.mou_number}?`)) {
                            deleteMouMutation.mutate(m.id);
                          }
                        }}
                        className="text-xs font-medium text-rose-700 underline-offset-4 hover:underline"
                      >
                        Delete
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-2xl border border-stone-200 bg-white p-6 shadow-2xs lg:col-span-5">
          <h2 className="mb-3 text-lg font-semibold text-stone-900">Deliverables and MUQ Pacing</h2>
          {!selectedDetail ? (
            <p className="text-xs text-stone-600">Select an MoU to inspect its pacing signals and deliverables.</p>
          ) : (
            <div className="space-y-4">
              <div className="border-b border-stone-100 pb-3">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-sm font-semibold text-stone-900">{selectedDetail.mou_number}</span>
                  {selectedDetail.muq_classification && <StatusPill value={selectedDetail.muq_classification} />}
                </div>
                <div className="text-xs text-stone-600">{selectedDetail.title}</div>
                <div className="mt-3 grid grid-cols-2 gap-3 rounded-lg bg-stone-50 p-3 text-xs">
                  <div>
                    <div className="text-stone-600">Execution Progress</div>
                    <div className="font-mono text-base font-bold text-stone-900">
                      {selectedDetail.execution_pct ?? 0}%
                    </div>
                  </div>
                  <div>
                    <div className="text-stone-600">Time Elapsed</div>
                    <div className="font-mono text-base font-bold text-stone-900">
                      {selectedDetail.elapsed_pct ?? 0}%
                    </div>
                  </div>
                </div>
              </div>

              {selectedDetail.deliverables?.length ? (
                selectedDetail.deliverables.map((d) => (
                  <div key={d.id} className="space-y-2 rounded-lg border border-stone-100 bg-stone-50 p-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-stone-900">{d.title}</span>
                      <StatusPill value={d.status} />
                    </div>
                    <DeliverableProgressBar completed={d.completed_count} target={d.target_count} />
                    {canTrackDeliverables && d.status !== "fulfilled" && (
                      <button
                        type="button"
                        onClick={() => incrementDeliverableMutation.mutate(d)}
                        disabled={incrementDeliverableMutation.isPending}
                        className="text-[11px] font-semibold text-teal-800 underline-offset-4 hover:underline"
                      >
                        Log completed unit
                      </button>
                    )}
                  </div>
                ))
              ) : (
                <p className="text-xs text-stone-600">No deliverables attached to this MoU yet.</p>
              )}

              {canWriteMous && (
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    addDeliverableMutation.mutate(selectedDetail.id);
                  }}
                  className="space-y-2 border-t border-stone-100 pt-3"
                >
                  <div className="text-xs font-semibold uppercase tracking-wide text-stone-600">
                    Add Deliverable
                  </div>
                  <input
                    required
                    placeholder="Deliverable title"
                    value={deliverableForm.title}
                    onChange={(e) => setDeliverableForm({ ...deliverableForm, title: e.target.value })}
                    className="w-full rounded border border-stone-300 px-2.5 py-1.5 text-xs"
                  />
                  <div className="flex gap-2">
                    <select
                      value={deliverableForm.deliverable_type}
                      onChange={(e) =>
                        setDeliverableForm({ ...deliverableForm, deliverable_type: e.target.value })
                      }
                      className="flex-1 rounded border border-stone-300 px-2 py-1.5 text-xs"
                    >
                      <option value="workshop">Workshop</option>
                      <option value="internship_seats">Internship Seats</option>
                      <option value="fdp">FDP</option>
                      <option value="placement_drive">Placement Drive</option>
                      <option value="lab_setup">Lab Setup</option>
                    </select>
                    <input
                      type="number"
                      min={1}
                      required
                      value={deliverableForm.target_count}
                      onChange={(e) => setDeliverableForm({ ...deliverableForm, target_count: e.target.value })}
                      className="w-16 rounded border border-stone-300 px-2 py-1.5 text-xs"
                    />
                    <button
                      type="submit"
                      disabled={addDeliverableMutation.isPending}
                      className="rounded bg-teal-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-teal-800"
                    >
                      Add
                    </button>
                  </div>
                </form>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
