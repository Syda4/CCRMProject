const STATUS_STYLES: Record<string, string> = {
  active: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
  fulfilled: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
  completed: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
  converted: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
  certified: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
  strategic: "bg-indigo-50 text-indigo-700 ring-indigo-600/20",
  tier_1: "bg-blue-50 text-blue-700 ring-blue-600/20",
  tier_2: "bg-sky-50 text-sky-700 ring-sky-600/20",
  onboarding: "bg-amber-50 text-amber-700 ring-amber-600/20",
  expiring_soon: "bg-amber-50 text-amber-700 ring-amber-600/20",
  in_progress: "bg-amber-50 text-amber-700 ring-amber-600/20",
  under_review: "bg-amber-50 text-amber-700 ring-amber-600/20",
  registration_open: "bg-blue-50 text-blue-700 ring-blue-600/20",
  high: "bg-orange-50 text-orange-700 ring-orange-600/20",
  urgent: "bg-rose-50 text-rose-700 ring-rose-600/20",
  overdue: "bg-rose-50 text-rose-700 ring-rose-600/20",
  expired: "bg-rose-50 text-rose-700 ring-rose-600/20",
  terminated: "bg-rose-50 text-rose-700 ring-rose-600/20",
  blacklisted: "bg-rose-50 text-rose-700 ring-rose-600/20",
  partial_failure: "bg-amber-50 text-amber-700 ring-amber-600/20",
  failed: "bg-rose-50 text-rose-700 ring-rose-600/20",
};

export function StatusPill({ value }: { value: string }) {
  const cls = STATUS_STYLES[value] ?? "bg-slate-100 text-slate-700 ring-slate-500/20";
  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset ${cls}`}>
      {value.replaceAll("_", " ")}
    </span>
  );
}

export function HealthScoreBar({ score }: { score: number }) {
  const color = score >= 75 ? "bg-emerald-500" : score >= 45 ? "bg-amber-500" : "bg-rose-500";
  return (
    <div className="flex items-center gap-2">
      <div className="h-2 w-24 overflow-hidden rounded-full bg-slate-200">
        <div className={`h-full rounded-full ${color}`} style={{ width: `${Math.min(100, Math.max(0, score))}%` }} />
      </div>
      <span className="text-xs font-semibold text-slate-700">{score}</span>
    </div>
  );
}

export function DeliverableProgressBar({ completed, target }: { completed: number; target: number }) {
  const pct = target > 0 ? Math.min(100, Math.round((completed / target) * 100)) : 0;
  return (
    <div className="space-y-1">
      <div className="flex justify-between text-xs text-slate-600">
        <span>
          {completed} / {target}
        </span>
        <span>{pct}%</span>
      </div>
      <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-200">
        <div className="h-full rounded-full bg-indigo-600" style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}
