const STATUS_STYLES: Record<string, string> = {
  active: "bg-emerald-50 text-emerald-800 ring-emerald-600/25",
  fulfilled: "bg-emerald-50 text-emerald-800 ring-emerald-600/25",
  completed: "bg-emerald-50 text-emerald-800 ring-emerald-600/25",
  converted: "bg-emerald-50 text-emerald-800 ring-emerald-600/25",
  certified: "bg-emerald-50 text-emerald-800 ring-emerald-600/25",
  strategic: "bg-teal-50 text-teal-800 ring-teal-700/25",
  tier_1: "bg-sky-50 text-sky-800 ring-sky-700/25",
  tier_2: "bg-cyan-50 text-cyan-800 ring-cyan-700/25",
  onboarding: "bg-amber-50 text-amber-800 ring-amber-600/25",
  expiring_soon: "bg-amber-50 text-amber-800 ring-amber-600/25",
  in_progress: "bg-amber-50 text-amber-800 ring-amber-600/25",
  under_review: "bg-amber-50 text-amber-800 ring-amber-600/25",
  registration_open: "bg-sky-50 text-sky-800 ring-sky-700/25",
  high: "bg-orange-50 text-orange-800 ring-orange-600/25",
  urgent: "bg-rose-50 text-rose-800 ring-rose-600/25",
  overdue: "bg-rose-50 text-rose-800 ring-rose-600/25",
  expired: "bg-rose-50 text-rose-800 ring-rose-600/25",
  terminated: "bg-rose-50 text-rose-800 ring-rose-600/25",
  blacklisted: "bg-rose-50 text-rose-800 ring-rose-600/25",
  partial_failure: "bg-amber-50 text-amber-800 ring-amber-600/25",
  failed: "bg-rose-50 text-rose-800 ring-rose-600/25",
};

export function StatusPill({ value }: { value: string }) {
  const cls = STATUS_STYLES[value] ?? "bg-stone-100 text-stone-700 ring-stone-500/20";
  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset ${cls}`}>
      {value.replaceAll("_", " ")}
    </span>
  );
}

export function HealthScoreBar({ score }: { score: number }) {
  const color = score >= 75 ? "bg-teal-600" : score >= 45 ? "bg-amber-500" : "bg-rose-600";
  return (
    <div className="flex items-center gap-2">
      <div className="h-2 w-24 overflow-hidden rounded-full bg-stone-200">
        <div className={`h-full rounded-full ${color}`} style={{ width: `${Math.min(100, Math.max(0, score))}%` }} />
      </div>
      <span className="font-mono text-xs font-semibold text-stone-700">{score}</span>
    </div>
  );
}

export function DeliverableProgressBar({ completed, target }: { completed: number; target: number }) {
  const pct = target > 0 ? Math.min(100, Math.round((completed / target) * 100)) : 0;
  return (
    <div className="space-y-1">
      <div className="flex justify-between font-mono text-xs text-stone-600">
        <span>
          {completed} / {target}
        </span>
        <span>{pct}%</span>
      </div>
      <div className="h-1.5 w-full overflow-hidden rounded-full bg-stone-200">
        <div className="h-full rounded-full bg-teal-700" style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}
