import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell } from "lucide-react";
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
      <div className="border-b border-stone-200 pb-5">
        <h1 className="text-3xl font-bold text-stone-900">Notifications</h1>
        <p className="mt-1 text-sm text-stone-600">
          Renewal reminders, overdue enquiry alerts, and roster processing updates
        </p>
      </div>

      {markReadMutation.error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-800">
          {markReadMutation.error instanceof ApiError
            ? markReadMutation.error.message
            : "Failed to mark notification read"}
        </div>
      )}

      <div className="rounded-2xl border border-stone-200 bg-white shadow-2xs">
        <div className="flex items-center justify-between border-b border-stone-200 px-5 py-3 text-xs font-semibold uppercase tracking-wide text-stone-600">
          <span className="flex items-center gap-2">
            <Bell className="h-4 w-4 text-teal-700" />
            Activity Feed
          </span>
          <span className="font-mono">{data?.unread_count ?? 0} unread</span>
        </div>

        {isLoading ? (
          <div className="p-5 text-sm text-stone-600">Loading notifications...</div>
        ) : data?.items.length === 0 ? (
          <div className="p-5 text-sm text-stone-600">No notifications yet.</div>
        ) : (
          <div className="divide-y divide-stone-100">
            {data?.items.map((n) => (
              <div
                key={n.id}
                className={`flex flex-wrap items-center justify-between gap-4 px-5 py-4 ${
                  n.is_read ? "bg-white" : "border-l-4 border-teal-700 bg-stone-50"
                }`}
              >
                <div>
                  <div className="flex items-center gap-2">
                    <StatusPill value={n.category} />
                    <span className="text-sm font-semibold text-stone-900">{n.title}</span>
                  </div>
                  <p className="mt-1 text-xs text-stone-700">{n.message}</p>
                  <div className="mt-1 text-[11px] text-stone-600">{new Date(n.created_at).toLocaleString()}</div>
                </div>
                {!n.is_read && (
                  <button
                    type="button"
                    onClick={() => markReadMutation.mutate(n.id)}
                    className="text-xs font-medium text-teal-800 underline-offset-4 hover:underline"
                  >
                    Mark read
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
