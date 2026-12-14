const STATUS_STYLES: Record<string, string> = {
  active: "bg-emerald-50 text-emerald-900 ring-emerald-700/25",
  fulfilled: "bg-emerald-50 text-emerald-900 ring-emerald-700/25",
  completed: "bg-emerald-50 text-emerald-900 ring-emerald-700/25",
  converted: "bg-emerald-50 text-emerald-900 ring-emerald-700/25",
  certified: "bg-emerald-50 text-emerald-900 ring-emerald-700/25",
  strategic: "bg-teal-50 text-teal-900 ring-teal-700/25",
  tier_1: "bg-sky-50 text-sky-900 ring-sky-700/25",
  tier_2: "bg-cyan-50 text-cyan-900 ring-cyan-700/25",
  onboarding: "bg-amber-50 text-amber-900 ring-amber-700/25",
  expiring_soon: "bg-amber-50 text-amber-900 ring-amber-700/25",
  in_progress: "bg-amber-50 text-amber-900 ring-amber-700/25",
  under_review: "bg-amber-50 text-amber-900 ring-amber-700/25",
  registration_open: "bg-sky-50 text-sky-900 ring-sky-700/25",
  high: "bg-orange-50 text-orange-900 ring-orange-700/25",
  urgent: "bg-rose-50 text-rose-900 ring-rose-700/25",
  overdue: "bg-rose-50 text-rose-900 ring-rose-700/25",
  expired: "bg-rose-50 text-rose-900 ring-rose-700/25",
  terminated: "bg-rose-50 text-rose-900 ring-rose-700/25",
  blacklisted: "bg-rose-50 text-rose-900 ring-rose-700/25",
  partial_failure: "bg-amber-50 text-amber-900 ring-amber-700/25",
  failed: "bg-rose-50 text-rose-900 ring-rose-700/25",
  over_performing: "bg-emerald-50 text-emerald-900 ring-emerald-700/25",
  on_pulse: "bg-teal-50 text-teal-900 ring-teal-700/25",
  under_utilized: "bg-amber-50 text-amber-900 ring-amber-700/25",
  zombie_mou: "bg-rose-50 text-rose-900 ring-rose-700/25",
  not_started: "bg-stone-100 text-stone-800 ring-stone-500/25",
  blackout_paused: "bg-sky-50 text-sky-900 ring-sky-700/25",
  cooling: "bg-amber-50 text-amber-900 ring-amber-700/25",
  dormant: "bg-rose-50 text-rose-900 ring-rose-700/25",
  corporate: "bg-teal-50 text-teal-900 ring-teal-700/25",
  college: "bg-amber-50 text-amber-900 ring-amber-700/25",
};

export function StatusPill({ value }: { value: string }) {
  const cls = STATUS_STYLES[value] ?? "bg-stone-100 text-stone-800 ring-stone-500/25";
  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset ${cls}`}>
      {value.replaceAll("_", " ")}
    </span>
  );
}

export function HealthScoreBar({ score }: { score: number }) {
  const color = score >= 75 ? "bg-teal-700" : score >= 45 ? "bg-amber-600" : "bg-rose-700";
  return (
    <div className="flex items-center gap-2">
      <div className="h-2 w-24 overflow-hidden rounded-full bg-stone-200">
        <div
          className={`h-full rounded-full transition-[width] duration-200 ${color}`}
          style={{ width: `${Math.min(100, Math.max(0, score))}%` }}
        />
      </div>
      <span className="font-mono text-xs font-semibold text-stone-800">{score}</span>
    </div>
  );
}

export function DeliverableProgressBar({ completed, target }: { completed: number; target: number }) {
  const pct = target > 0 ? Math.min(100, Math.round((completed / target) * 100)) : 0;
  return (
    <div className="space-y-1">
      <div className="flex justify-between font-mono text-xs text-stone-700">
        <span>
          {completed} of {target}
        </span>
        <span>{pct}%</span>
      </div>
      <div className="h-1.5 w-full overflow-hidden rounded-full bg-stone-200">
        <div
          className="h-full rounded-full bg-teal-700 transition-[width] duration-200"
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}
