import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";
import { useState } from "react";
import { DeliverableProgressBar, StatusPill } from "../components/Badges";
import { apiFetch } from "../lib/api";
import type { MoU, PagedResponse } from "../types/api";

export function MousPage() {
  const qc = useQueryClient();
  const [statusFilter, setStatusFilter] = useState("");
  const [selectedMouId, setSelectedMouId] = useState<string | null>(null);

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

  const transitionMutation = useMutation({
    mutationFn: ({ id, version, status }: { id: string; version: number; status: string }) =>
      apiFetch<MoU>(`/mous/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ version, status }),
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["mous"] });
      void qc.invalidateQueries({ queryKey: ["mou-detail", selectedMouId] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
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
    onSuccess: (child) => {
      setSelectedMouId(child.id);
      void qc.invalidateQueries({ queryKey: ["mous"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">MoUs & Deliverable Burn-Rate</h1>
          <p className="text-sm text-slate-500">
            Track contract statuses, expiry windows, optimistic concurrency locks, and one-click renewals
          </p>
        </div>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
        >
          <option value="">All Statuses</option>
          <option value="draft">Draft</option>
          <option value="under_review">Under Review</option>
          <option value="active">Active</option>
          <option value="expiring_soon">Expiring Soon</option>
          <option value="renewed">Renewed</option>
          <option value="expired">Expired</option>
        </select>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white shadow-xs lg:col-span-2">
          <div className="border-b border-slate-200 px-4 py-3 text-xs font-semibold uppercase tracking-wide text-slate-500">
            MoU Portfolio ({mousResp?.total ?? 0})
          </div>
          {isLoading ? (
            <div className="p-4 text-sm text-slate-500">Loading MoUs...</div>
          ) : (
            <div className="divide-y divide-slate-100">
              {mousResp?.items.map((m) => (
                <div
                  key={m.id}
                  onClick={() => setSelectedMouId(m.id)}
                  className={`flex cursor-pointer flex-wrap items-center justify-between gap-3 px-4 py-3.5 transition hover:bg-slate-50 ${
                    selectedMouId === m.id ? "bg-indigo-50/70" : ""
                  }`}
                >
                  <div>
                    <div className="font-semibold text-slate-900">{m.title}</div>
                    <div className="text-xs text-slate-500">
                      {m.mou_number} • Effective {m.effective_date} → Expiry {m.expiry_date} • v{m.version}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <StatusPill value={m.status} />
                    {m.status === "draft" && (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          transitionMutation.mutate({ id: m.id, version: m.version, status: "active" });
                        }}
                        className="rounded bg-emerald-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-emerald-700"
                      >
                        Activate
                      </button>
                    )}
                    {(m.status === "active" || m.status === "expiring_soon") && (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          renewMutation.mutate(m);
                        }}
                        className="inline-flex items-center gap-1 rounded bg-indigo-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-indigo-700"
                      >
                        <RefreshCw className="h-3 w-3" />
                        Renew
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <h2 className="mb-3 text-base font-semibold text-slate-900">Deliverable Progress</h2>
          {!selectedDetail ? (
            <p className="text-xs text-slate-400">Select an MoU to inspect deliverable burn-rate bars.</p>
          ) : (
            <div className="space-y-4">
              <div className="border-b border-slate-100 pb-2">
                <div className="text-sm font-semibold text-slate-900">{selectedDetail.mou_number}</div>
                <div className="text-xs text-slate-500">{selectedDetail.title}</div>
              </div>
              {selectedDetail.deliverables?.length ? (
                selectedDetail.deliverables.map((d) => (
                  <div key={d.id} className="space-y-1.5 rounded-lg border border-slate-100 bg-slate-50 p-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-slate-800">{d.title}</span>
                      <StatusPill value={d.status} />
                    </div>
                    <DeliverableProgressBar completed={d.completed_count} target={d.target_count} />
                  </div>
                ))
              ) : (
                <p className="text-xs text-slate-500">No deliverables attached to this MoU yet.</p>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
