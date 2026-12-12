import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Clock } from "lucide-react";
import { StatusPill } from "../components/Badges";
import { ApiError, apiFetch } from "../lib/api";
import type { Enquiry, FollowUpActivity, PagedResponse } from "../types/api";

const KANBAN_COLUMNS = ["new", "qualified", "proposal_sent", "converted", "lost"] as const;

export function EnquiriesPage() {
  const qc = useQueryClient();

  const { data: enquiriesResp } = useQuery({
    queryKey: ["enquiries"],
    queryFn: () => apiFetch<PagedResponse<Enquiry>>("/enquiries?limit=50"),
  });

  const { data: activitiesResp } = useQuery({
    queryKey: ["activities"],
    queryFn: () => apiFetch<PagedResponse<FollowUpActivity>>("/activities?limit=20"),
  });

  const moveStageMutation = useMutation({
    mutationFn: ({ id, version, status }: { id: string; version: number; status: string }) =>
      apiFetch<Enquiry>(`/enquiries/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ version, status }),
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["enquiries"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  // Optimistic status toggle for follow-up completion
  const completeActivityMutation = useMutation({
    mutationFn: (activityId: string) =>
      apiFetch<FollowUpActivity>(`/activities/${activityId}/complete`, {
        method: "PATCH",
        body: JSON.stringify({ outcome: "positive" }),
      }),
    onMutate: async (activityId) => {
      await qc.cancelQueries({ queryKey: ["activities"] });
      const prev = qc.getQueryData<PagedResponse<FollowUpActivity>>(["activities"]);
      if (prev) {
        qc.setQueryData<PagedResponse<FollowUpActivity>>(["activities"], {
          ...prev,
          items: prev.items.map((a) => (a.id === activityId ? { ...a, status: "completed", outcome: "positive" } : a)),
        });
      }
      return { prev };
    },
    onError: (_err, _id, ctx) => {
      if (ctx?.prev) qc.setQueryData(["activities"], ctx.prev);
    },
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: ["activities"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  const enquiries = enquiriesResp?.items ?? [];
  const activeError = moveStageMutation.error ?? completeActivityMutation.error;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-stone-900">Enquiry Pipeline & Follow-Up Activities</h1>
        <p className="text-sm text-stone-500">
          Kanban stage management with SLA monitoring and optimistic follow-up completion
        </p>
      </div>

      {activeError && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700">
          {activeError instanceof ApiError ? activeError.message : "Operation failed"}
        </div>
      )}

      {/* Kanban Board */}
      <div className="grid gap-4 md:grid-cols-3 xl:grid-cols-5">
        {KANBAN_COLUMNS.map((col) => {
          const cards = enquiries.filter((e) => e.status === col);
          return (
            <div key={col} className="flex flex-col rounded-xl border border-stone-200 bg-stone-100/70 p-3">
              <div className="mb-3 flex items-center justify-between">
                <span className="text-xs font-bold uppercase tracking-wider text-stone-700">
                  {col.replaceAll("_", " ")}
                </span>
                <span className="rounded-full bg-white px-2 py-0.5 font-mono text-xs font-semibold text-stone-600">
                  {cards.length}
                </span>
              </div>
              <div className="space-y-2.5">
                {cards.map((card) => (
                  <div key={card.id} className="rounded-lg border border-stone-200 bg-white p-3 shadow-2xs">
                    <div className="mb-1.5 flex items-center justify-between gap-2">
                      <StatusPill value={card.priority} />
                      <span className="font-mono text-[11px] text-stone-400">v{card.version}</span>
                    </div>
                    <div className="text-sm font-semibold text-stone-900">{card.subject}</div>
                    <div className="mt-1 line-clamp-2 text-xs text-stone-500">{card.description}</div>
                    {col !== "converted" && col !== "lost" && (
                      <div className="mt-3 flex flex-wrap gap-1.5">
                        {col === "new" && (
                          <button
                            type="button"
                            onClick={() =>
                              moveStageMutation.mutate({ id: card.id, version: card.version, status: "qualified" })
                            }
                            className="rounded bg-teal-50 px-2 py-1 text-[11px] font-medium text-teal-800 hover:bg-teal-100"
                          >
                            Qualify →
                          </button>
                        )}
                        {col === "qualified" && (
                          <button
                            type="button"
                            onClick={() =>
                              moveStageMutation.mutate({ id: card.id, version: card.version, status: "proposal_sent" })
                            }
                            className="rounded bg-teal-50 px-2 py-1 text-[11px] font-medium text-teal-800 hover:bg-teal-100"
                          >
                            Send Proposal →
                          </button>
                        )}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          );
        })}
      </div>

      {/* Follow-Up Activities */}
      <div className="rounded-xl border border-stone-200 bg-white p-5 shadow-2xs">
        <h2 className="mb-4 flex items-center gap-2 text-base font-semibold text-stone-900">
          <Clock className="h-4 w-4 text-teal-700" />
          Follow-Up Activity Queue ({activitiesResp?.total ?? 0})
        </h2>
        <div className="divide-y divide-stone-100">
          {activitiesResp?.items.map((act) => (
            <div key={act.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
              <div>
                <div className="text-sm font-medium text-stone-900">{act.subject}</div>
                <div className="text-xs text-stone-500">
                  {act.activity_type.replaceAll("_", " ")} •{" "}
                  {act.next_follow_up_at ? `Next: ${new Date(act.next_follow_up_at).toLocaleString()}` : "No next date"}
                </div>
              </div>
              <div className="flex items-center gap-2">
                <StatusPill value={act.status} />
                {act.status !== "completed" && (
                  <button
                    type="button"
                    onClick={() => completeActivityMutation.mutate(act.id)}
                    className="inline-flex items-center gap-1 rounded-lg bg-emerald-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-800"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    Complete
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
