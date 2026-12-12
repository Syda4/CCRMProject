import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, Building2, CalendarCheck2, FileWarning, Zap } from "lucide-react";
import { Link } from "react-router-dom";
import { HealthScoreBar, StatusPill } from "../components/Badges";
import { apiFetch } from "../lib/api";
import type { DashboardSummary } from "../types/api";

export function DashboardPage() {
  const { data, isLoading, error } = useQuery({
    queryKey: ["dashboard", "summary"],
    queryFn: () => apiFetch<DashboardSummary>("/dashboard/summary"),
  });

  if (isLoading) {
    return <div className="p-8 text-sm text-stone-500">Loading executive metrics...</div>;
  }
  if (error || !data) {
    return (
      <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
        Unable to load dashboard summary. Verify FastAPI backend is running.
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-stone-900">Executive Partnership Dashboard</h1>
          <p className="text-sm text-stone-500">
            Real-time health scores, MoU renewal radar, SLA alerts, and student engagement metrics
          </p>
        </div>
        {data.cached && (
          <span className="inline-flex items-center gap-1.5 rounded-full bg-teal-50 px-3 py-1 text-xs font-medium text-teal-800 ring-1 ring-teal-700/20">
            <Zap className="h-3.5 w-3.5" />
            Redis Cached (30s TTL)
          </span>
        )}
      </div>

      {/* KPI Cards */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <div className="rounded-xl border border-stone-200 bg-white p-5 shadow-2xs">
          <div className="flex items-center justify-between text-xs font-semibold uppercase tracking-wide text-stone-500">
            <span>Partner Colleges</span>
            <Building2 className="h-4 w-4 text-teal-700" />
          </div>
          <div className="mt-2 font-mono text-3xl font-bold text-stone-900">{data.total_colleges}</div>
          <div className="mt-1 text-xs text-stone-500">
            {data.active_colleges} active • Avg Score {data.avg_relationship_score}/100
          </div>
        </div>

        <div className="rounded-xl border border-stone-200 bg-white p-5 shadow-2xs">
          <div className="flex items-center justify-between text-xs font-semibold uppercase tracking-wide text-stone-500">
            <span>Active MoUs</span>
            <FileWarning className="h-4 w-4 text-amber-600" />
          </div>
          <div className="mt-2 font-mono text-3xl font-bold text-stone-900">{data.mou_radar.active_total}</div>
          <div className="mt-1 text-xs text-amber-700">
            {data.mou_radar.expiring_30d} expiring within 30 days
          </div>
        </div>

        <div className="rounded-xl border border-stone-200 bg-white p-5 shadow-2xs">
          <div className="flex items-center justify-between text-xs font-semibold uppercase tracking-wide text-stone-500">
            <span>Open Enquiries</span>
            <AlertTriangle className="h-4 w-4 text-rose-600" />
          </div>
          <div className="mt-2 font-mono text-3xl font-bold text-stone-900">{data.open_enquiries}</div>
          <div className="mt-1 text-xs text-rose-700">
            {data.overdue_sla_enquiries} overdue SLA • {data.overdue_follow_ups} overdue follow-ups
          </div>
        </div>

        <div className="rounded-xl border border-stone-200 bg-white p-5 shadow-2xs">
          <div className="flex items-center justify-between text-xs font-semibold uppercase tracking-wide text-stone-500">
            <span>Events & Students</span>
            <CalendarCheck2 className="h-4 w-4 text-sky-700" />
          </div>
          <div className="mt-2 font-mono text-3xl font-bold text-stone-900">{data.total_student_engagements}</div>
          <div className="mt-1 text-xs text-stone-500">
            {data.upcoming_events} upcoming events scheduled
          </div>
        </div>
      </div>

      {/* Renewal Radar + Top Health Leaderboard */}
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="rounded-xl border border-stone-200 bg-white p-6 shadow-2xs">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-base font-semibold text-stone-900">MoU Renewal Radar</h2>
            <Link to="/mous" className="text-xs font-medium text-teal-700 hover:underline">
              View All →
            </Link>
          </div>
          <div className="space-y-3">
            <div className="flex items-center justify-between rounded-lg bg-rose-50 px-4 py-3">
              <span className="text-sm font-medium text-rose-900">Critical (≤ 7 days)</span>
              <span className="font-mono text-lg font-bold text-rose-700">{data.mou_radar.expiring_7d}</span>
            </div>
            <div className="flex items-center justify-between rounded-lg bg-amber-50 px-4 py-3">
              <span className="text-sm font-medium text-amber-900">Action Window (≤ 30 days)</span>
              <span className="font-mono text-lg font-bold text-amber-700">{data.mou_radar.expiring_30d}</span>
            </div>
            <div className="flex items-center justify-between rounded-lg bg-teal-50 px-4 py-3">
              <span className="text-sm font-medium text-teal-900">Early Notice (≤ 90 days)</span>
              <span className="font-mono text-lg font-bold text-teal-800">{data.mou_radar.expiring_90d}</span>
            </div>
          </div>
        </div>

        <div className="rounded-xl border border-stone-200 bg-white p-6 shadow-2xs lg:col-span-2">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-base font-semibold text-stone-900">Relationship Health Leaderboard</h2>
            <Link to="/colleges" className="text-xs font-medium text-teal-700 hover:underline">
              Colleges 360° →
            </Link>
          </div>
          {data.top_colleges.length === 0 ? (
            <p className="text-sm text-stone-500">No colleges recorded yet.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-stone-200 text-xs uppercase text-stone-500">
                    <th className="py-2">Institution</th>
                    <th className="py-2">Code</th>
                    <th className="py-2">Tier</th>
                    <th className="py-2">Health Score</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-stone-100">
                  {data.top_colleges.map((c) => (
                    <tr key={c.id}>
                      <td className="py-3 font-medium text-stone-900">{c.name}</td>
                      <td className="py-3 font-mono text-xs text-stone-500">{c.code}</td>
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
    </div>
  );
}
