import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, Check } from "lucide-react";
import { StatusPill } from "../components/Badges";
import { ApiError, apiFetch } from "../lib/api";
import type { NotificationItem } from "../types/api";

export function NotificationsPage() {
  const qc = useQueryClient();

  const { data, isLoading } = useQuery({
    queryKey: ["notifications", "all"],
    queryFn: () =>
      apiFetch<{ items: NotificationItem[]; total: number; unread_count: number }>("/notifications?limit=50"),
  });

  const markReadMutation = useMutation({
    mutationFn: (id: string) => apiFetch<NotificationItem>(`/notifications/${id}/read`, { method: "PATCH" }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["notifications"] });
    },
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-stone-900">Alerts & Notifications</h1>
        <p className="text-sm text-stone-500">
          Automated MoU expiry warnings, SLA breach alerts, follow-up reminders, and roster import updates
        </p>
      </div>

      {markReadMutation.error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700">
          {markReadMutation.error instanceof ApiError
            ? markReadMutation.error.message
            : "Failed to mark notification read"}
        </div>
      )}

      <div className="rounded-xl border border-stone-200 bg-white shadow-2xs">
        <div className="flex items-center justify-between border-b border-stone-200 px-5 py-3 text-xs font-semibold uppercase tracking-wide text-stone-500">
          <span className="flex items-center gap-2">
            <Bell className="h-4 w-4 text-teal-700" />
            Feed ({data?.total ?? 0})
          </span>
          <span className="font-mono">{data?.unread_count ?? 0} unread</span>
        </div>

        {isLoading ? (
          <div className="p-5 text-sm text-stone-500">Loading notifications...</div>
        ) : data?.items.length === 0 ? (
          <div className="p-5 text-sm text-stone-500">No notifications yet.</div>
        ) : (
          <div className="divide-y divide-stone-100">
            {data?.items.map((n) => (
              <div
                key={n.id}
                className={`flex flex-wrap items-center justify-between gap-4 px-5 py-4 ${
                  n.is_read ? "bg-white" : "bg-teal-50/40"
                }`}
              >
                <div>
                  <div className="flex items-center gap-2">
                    <StatusPill value={n.category} />
                    <span className="text-sm font-semibold text-stone-900">{n.title}</span>
                  </div>
                  <p className="mt-1 text-xs text-stone-600">{n.message}</p>
                  <div className="mt-1 text-[11px] text-stone-400">{new Date(n.created_at).toLocaleString()}</div>
                </div>
                {!n.is_read && (
                  <button
                    type="button"
                    onClick={() => markReadMutation.mutate(n.id)}
                    className="inline-flex items-center gap-1 rounded-lg border border-stone-300 bg-white px-3 py-1.5 text-xs font-medium text-stone-700 hover:bg-stone-50"
                  >
                    <Check className="h-3.5 w-3.5 text-emerald-700" />
                    Mark Read
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
