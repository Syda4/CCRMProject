import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BarChart3, RefreshCw, X, Zap } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { HealthScoreBar, StatusPill } from "../components/Badges";
import { useAuth } from "../context/AuthContext";
import { apiFetch } from "../lib/api";
import { hasPermission } from "../lib/permissions";
import type { DashboardSummary } from "../types/api";

export function DashboardPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const canRecompute = hasPermission(user?.role, "colleges:write");
  const [queueTab, setQueueTab] = useState<"mous" | "colleges">("mous");
  const [analyticsOpen, setAnalyticsOpen] = useState(false);
  const [recomputeMessage, setRecomputeMessage] = useState<string | null>(null);

  const { data, isLoading, error } = useQuery({
    queryKey: ["dashboard", "summary"],
    queryFn: () => apiFetch<DashboardSummary>("/dashboard/summary"),
  });

  const recomputeMutation = useMutation({
    mutationFn: () =>
      apiFetch<{ colleges_updated: number; mous_evaluated: number; overdue_follow_ups: number }>(
        "/dashboard/recompute-signals",
        { method: "POST" }
      ),
    onSuccess: (res) => {
      setRecomputeMessage(
        `Updated ${res.colleges_updated} colleges, evaluated ${res.mous_evaluated} MoUs, found ${res.overdue_follow_ups} overdue follow-ups.`
      );
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
      void qc.invalidateQueries({ queryKey: ["colleges"] });
    },
  });

  if (isLoading) {
    return <div className="p-8 text-sm text-stone-600">Loading partnership metrics...</div>;
  }
  if (error || !data) {
    return (
      <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
        Unable to load dashboard summary. Verify the FastAPI backend is running.
      </div>
    );
  }

  const flaggedMous = data.flagged_mous ?? [];
  const flaggedColleges = data.flagged_colleges ?? [];
  const signalCount = flaggedMous.length + flaggedColleges.length;
  const pulseDist = data.pulse_distribution ?? {};
  const stageCounts = data.enquiry_stage_counts ?? {};
  const maxPulse = Math.max(1, ...Object.values(pulseDist));
  const maxStage = Math.max(1, ...Object.values(stageCounts));

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-stone-200 pb-5">
        <div>
          <div className="mb-1 flex items-center gap-2 text-xs font-medium text-stone-600">
            <span className="rounded bg-stone-100 px-2 py-0.5 font-mono uppercase text-stone-800">
              {user?.region_scope || "Global Portfolio"}
            </span>
            <span>{signalCount} signals needing attention</span>
          </div>
          <h1 className="text-3xl font-bold text-stone-900">Relationship Observatory</h1>
          <p className="mt-1 text-sm text-stone-600">
            Institutional pulse tracking, MoU utilization quotient, and active campus operations
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-4">
          {data.cached && (
            <span className="inline-flex items-center gap-1.5 rounded-full bg-stone-100 px-3 py-1 text-xs font-medium text-stone-700">
              <Zap className="h-3.5 w-3.5 text-teal-700" />
              Cached 30s
            </span>
          )}
          <button
            type="button"
            onClick={() => setAnalyticsOpen(true)}
            className="inline-flex items-center gap-1.5 text-sm font-medium text-stone-700 underline-offset-4 hover:text-stone-950 hover:underline"
          >
            <BarChart3 className="h-4 w-4 text-teal-700" />
            Analytics Drawer
          </button>
          {canRecompute && (
            <button
              type="button"
              disabled={recomputeMutation.isPending}
              onClick={() => recomputeMutation.mutate()}
              className="inline-flex items-center gap-2 rounded-lg bg-teal-700 px-4 py-2 text-sm font-semibold text-white transition-colors duration-150 hover:bg-teal-800 disabled:opacity-60"
            >
              <RefreshCw className={`h-4 w-4 ${recomputeMutation.isPending ? "animate-spin" : ""}`} />
              {recomputeMutation.isPending ? "Recalculating..." : "Recalculate Signals"}
            </button>
          )}
        </div>
      </div>

      {recomputeMessage && (
        <div className="flex items-center justify-between rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-900">
          <span>{recomputeMessage}</span>
          <button
            type="button"
            onClick={() => setRecomputeMessage(null)}
            className="font-medium underline-offset-4 hover:underline"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Asymmetric Portfolio Summary */}
      <div className="grid gap-6 lg:grid-cols-12">
        <div className="flex flex-col justify-between rounded-2xl border border-stone-200 bg-white p-7 shadow-2xs lg:col-span-7">
          <div>
            <div className="text-xs font-semibold uppercase tracking-wider text-stone-600">
              Partner Colleges and MoU Pacing
            </div>
            <div className="mt-3 flex flex-wrap items-baseline gap-6">
              <span className="font-mono text-5xl font-bold text-stone-900">{data.total_colleges}</span>
              <span className="text-sm text-stone-600">
                {data.active_colleges} active accounts with an average health score of{" "}
                <span className="font-mono font-semibold text-stone-900">{data.avg_relationship_score}</span> of 100
              </span>
            </div>
          </div>

          <div className="mt-8 grid grid-cols-3 gap-6 border-t border-stone-100 pt-5">
            <div>
              <div className="text-xs font-medium text-stone-600">Portfolio Avg MUQ</div>
              <div className="mt-1 font-mono text-2xl font-bold text-stone-900">{data.portfolio_avg_muq ?? 0}%</div>
              <div className="mt-0.5 text-xs text-rose-800">{data.zombie_mous ?? 0} zombie agreements</div>
            </div>
            <div>
              <div className="text-xs font-medium text-stone-600">Active MoUs</div>
              <div className="mt-1 font-mono text-2xl font-bold text-stone-900">{data.mou_radar.active_total}</div>
              <div className="mt-0.5 text-xs text-amber-800">
                {data.mou_radar.expiring_30d} expiring within 30 days
              </div>
            </div>
            <div>
              <div className="text-xs font-medium text-stone-600">Student Engagements</div>
              <div className="mt-1 font-mono text-2xl font-bold text-stone-900">
                {data.total_student_engagements}
              </div>
              <div className="mt-0.5 text-xs text-stone-600">{data.upcoming_events} upcoming events</div>
            </div>
          </div>
        </div>

        {/* Summary Synthesis Card */}
        <div className="flex flex-col justify-between rounded-2xl border border-stone-200 bg-white p-6 shadow-2xs lg:col-span-5">
          <div>
            <div className="flex items-center justify-between border-b border-stone-100 pb-3">
              <h2 className="text-lg font-semibold text-stone-900">Summary Synthesis</h2>
              <span className="font-mono text-xs text-teal-800">
                Resonance {data.skill_resonance_pct ?? 0}%
              </span>
            </div>
            <p className="mt-3 text-xs text-stone-600">
              Share of corporate-demanded skills currently offered across partner campuses and student cohorts.
            </p>
            {data.top_untapped_skills && data.top_untapped_skills.length > 0 ? (
              <div className="mt-3">
                <div className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-stone-600">
                  Untapped Demanded Skills
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {data.top_untapped_skills.map((skill) => (
                    <span key={skill} className="rounded bg-stone-100 px-2.5 py-1 text-xs font-medium text-stone-800">
                      {skill}
                    </span>
                  ))}
                </div>
              </div>
            ) : (
              <p className="mt-3 text-xs text-emerald-800">All demanded skills are represented across campuses.</p>
            )}
          </div>

          <div className="mt-5 divide-y divide-stone-100 border-t border-stone-100 pt-2 text-sm">
            <div className="flex items-center justify-between py-2.5">
              <span className="text-stone-700">Open Enquiries</span>
              <span className="font-mono font-bold text-stone-900">
                {data.open_enquiries}{" "}
                <span className="text-xs font-normal text-rose-800">
                  {data.overdue_sla_enquiries} overdue SLA
                </span>
              </span>
            </div>
            <div className="flex items-center justify-between pt-2.5">
              <span className="text-stone-700">Scheduled Follow-Ups</span>
              <span className="font-mono font-bold text-stone-900">
                {data.scheduled_follow_ups}{" "}
                <span className="text-xs font-normal text-stone-600">{data.overdue_follow_ups} overdue</span>
              </span>
            </div>
          </div>
        </div>
      </div>

      {/* Human Action Queue and Leaderboard */}
      <div className="grid gap-6 lg:grid-cols-12">
        <div className="rounded-2xl border border-stone-200 bg-white p-6 shadow-2xs lg:col-span-5">
          <div className="mb-4 flex items-center justify-between border-b border-stone-100 pb-3">
            <h2 className="text-lg font-semibold text-stone-900">Action Queue</h2>
            <div className="flex gap-4 text-xs font-medium">
              <button
                type="button"
                onClick={() => setQueueTab("mous")}
                className={
                  queueTab === "mous"
                    ? "font-semibold text-teal-800 underline underline-offset-4"
                    : "text-stone-600 hover:text-stone-900"
                }
              >
                MoUs Flagged {flaggedMous.length}
              </button>
              <button
                type="button"
                onClick={() => setQueueTab("colleges")}
                className={
                  queueTab === "colleges"
                    ? "font-semibold text-teal-800 underline underline-offset-4"
                    : "text-stone-600 hover:text-stone-900"
                }
              >
                Cooling and Dormant {flaggedColleges.length}
              </button>
            </div>
          </div>

          {queueTab === "mous" ? (
            flaggedMous.length === 0 ? (
              <p className="text-xs text-stone-600">No MoUs currently flagged for review.</p>
            ) : (
              <div className="divide-y divide-stone-100">
                {flaggedMous.map((m) => (
                  <div key={m.id} className="flex items-center justify-between gap-2 py-3 text-xs">
                    <div>
                      <Link
                        to="/mous"
                        className="font-mono font-semibold text-teal-800 underline-offset-4 hover:underline"
                      >
                        {m.mou_number}
                      </Link>
                      <div className="text-stone-700">{m.title}</div>
                    </div>
                    <div className="flex items-center gap-2">
                      <StatusPill value={m.muq_classification} />
                      <span className="font-mono text-stone-700">{m.muq_score}%</span>
                    </div>
                  </div>
                ))}
              </div>
            )
          ) : flaggedColleges.length === 0 ? (
            <p className="text-xs text-stone-600">All partner colleges have healthy pulse windows.</p>
          ) : (
            <div className="divide-y divide-stone-100">
              {flaggedColleges.map((c) => (
                <div key={c.id} className="flex items-center justify-between gap-2 py-3 text-xs">
                  <div>
                    <Link
                      to="/colleges"
                      className="font-semibold text-teal-800 underline-offset-4 hover:underline"
                    >
                      {c.name}
                    </Link>
                    <div className="font-mono text-stone-600">{c.code}</div>
                  </div>
                  <div className="flex items-center gap-2">
                    <StatusPill value={c.pulse_status} />
                    <span className="font-mono text-stone-700">{c.days_remaining}d left</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-2xl border border-stone-200 bg-white p-6 shadow-2xs lg:col-span-7">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-lg font-semibold text-stone-900">Relationship Health Leaderboard</h2>
            <Link to="/colleges" className="text-xs font-medium text-teal-800 underline-offset-4 hover:underline">
              Browse directory
            </Link>
          </div>
          {data.top_colleges.length === 0 ? (
            <p className="text-sm text-stone-600">No partner colleges recorded yet.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-stone-200 text-xs uppercase text-stone-600">
                    <th className="py-2 font-semibold">Institution</th>
                    <th className="py-2 font-semibold">Code</th>
                    <th className="py-2 font-semibold">Tier</th>
                    <th className="py-2 font-semibold">Health</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-stone-100">
                  {data.top_colleges.map((c) => (
                    <tr key={c.id}>
                      <td className="py-3 font-medium text-stone-900">{c.name}</td>
                      <td className="py-3 font-mono text-xs text-stone-600">{c.code}</td>
                      <td className="py-3">
                        <StatusPill value={c.tier} />
                      </td>
                      <td className="py-3">
                        <HealthScoreBar score={c.relationship_score} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      {/* Analytics Slide-Over Drawer */}
      {analyticsOpen && (
        <div className="fixed inset-0 z-50 flex justify-end">
          <div className="fixed inset-0 bg-stone-950/50" onClick={() => setAnalyticsOpen(false)} />
          <div className="relative z-10 flex h-full w-full max-w-md flex-col gap-6 overflow-y-auto border-l border-stone-200 bg-white p-6 shadow-xl">
            <div className="flex items-center justify-between border-b border-stone-200 pb-4">
              <h2 className="text-xl font-bold text-stone-900">Portfolio Analytics</h2>
              <button
                type="button"
                onClick={() => setAnalyticsOpen(false)}
                className="rounded p-1 text-stone-600 hover:text-stone-950"
                aria-label="Close analytics drawer"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div>
              <h3 className="mb-3 text-xs font-semibold uppercase tracking-wide text-stone-600">
                Academic Pulse Distribution
              </h3>
              <div className="space-y-2.5 text-xs">
                {Object.entries(pulseDist).map(([label, count]) => (
                  <div key={label} className="space-y-1">
                    <div className="flex justify-between">
                      <span className="capitalize text-stone-800">{label.replaceAll("_", " ")}</span>
                      <span className="font-mono font-semibold text-stone-900">{count}</span>
                    </div>
                    <div className="h-2 w-full rounded-full bg-stone-100">
                      <div
                        className="h-full rounded-full bg-teal-700"
                        style={{ width: `${Math.round((count / maxPulse) * 100)}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <div>
              <h3 className="mb-3 text-xs font-semibold uppercase tracking-wide text-stone-600">
                MoU Renewal Windows
              </h3>
              <div className="space-y-2 text-xs">
                <div className="flex justify-between rounded bg-stone-50 px-3 py-2">
                  <span>Due within 7 days</span>
                  <span className="font-mono font-bold text-rose-800">{data.mou_radar.expiring_7d}</span>
                </div>
                <div className="flex justify-between rounded bg-stone-50 px-3 py-2">
                  <span>Due within 30 days</span>
                  <span className="font-mono font-bold text-amber-900">{data.mou_radar.expiring_30d}</span>
                </div>
                <div className="flex justify-between rounded bg-stone-50 px-3 py-2">
                  <span>Due within 90 days</span>
                  <span className="font-mono font-bold text-teal-900">{data.mou_radar.expiring_90d}</span>
                </div>
              </div>
            </div>

            <div>
              <h3 className="mb-3 text-xs font-semibold uppercase tracking-wide text-stone-600">
                Open Enquiry Stage Volume
              </h3>
              {Object.keys(stageCounts).length === 0 ? (
                <p className="text-xs text-stone-600">No open enquiries in the pipeline.</p>
              ) : (
                <div className="space-y-2.5 text-xs">
                  {Object.entries(stageCounts).map(([stage, count]) => (
                    <div key={stage} className="space-y-1">
                      <div className="flex justify-between">
                        <span className="capitalize text-stone-800">{stage.replaceAll("_", " ")}</span>
                        <span className="font-mono font-semibold text-stone-900">{count}</span>
                      </div>
                      <div className="h-2 w-full rounded-full bg-stone-100">
                        <div
                          className="h-full rounded-full bg-stone-700"
                          style={{ width: `${Math.round((count / maxStage) * 100)}%` }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
