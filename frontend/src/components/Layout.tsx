import { useQuery } from "@tanstack/react-query";
import {
  Bell,
  Building2,
  CalendarDays,
  FileSignature,
  LayoutDashboard,
  LogOut,
  MessageSquareMore,
} from "lucide-react";
import { NavLink, Outlet } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { apiFetch } from "../lib/api";
import type { NotificationItem } from "../types/api";

const NAV_ITEMS = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/colleges", label: "Colleges 360°", icon: Building2 },
  { to: "/mous", label: "MoUs & Deliverables", icon: FileSignature },
  { to: "/enquiries", label: "Enquiries & Follow-Ups", icon: MessageSquareMore },
  { to: "/events", label: "Events & Rosters", icon: CalendarDays },
  { to: "/notifications", label: "Notifications", icon: Bell },
];

export function Layout() {
  const { user, logout } = useAuth();

  const { data: notifData } = useQuery({
    queryKey: ["notifications", "unread-badge"],
    queryFn: () =>
      apiFetch<{ items: NotificationItem[]; total: number; unread_count: number }>(
        "/notifications?unread_only=true&limit=1"
      ),
    refetchInterval: 30_000,
  });

  const unreadCount = notifData?.unread_count ?? 0;

  return (
    <div className="flex min-h-screen bg-stone-50">
      <aside className="flex w-64 flex-col border-r border-stone-800 bg-stone-950 text-stone-100">
        <div className="flex items-center gap-3 border-b border-stone-800 px-5 py-4">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-teal-700 font-mono text-sm font-bold text-white">
            CR
          </div>
          <div>
            <div className="text-sm font-bold tracking-tight text-stone-50">CCRM Platform</div>
            <div className="text-xs text-stone-400">College Corporate CRM</div>
          </div>
        </div>

        <nav className="flex-1 space-y-1 px-3 py-4">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              className={({ isActive }) =>
                `flex items-center justify-between rounded-lg px-3 py-2.5 text-sm font-medium transition ${
                  isActive
                    ? "bg-teal-700 text-white shadow-xs"
                    : "text-stone-300 hover:bg-stone-900 hover:text-stone-50"
                }`
              }
            >
              <span className="flex items-center gap-3">
                <Icon className="h-4 w-4" />
                {label}
              </span>
              {to === "/notifications" && unreadCount > 0 && (
                <span className="rounded-full bg-amber-600 px-2 py-0.5 font-mono text-[11px] font-semibold text-white">
                  {unreadCount}
                </span>
              )}
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-stone-800 p-4">
          <div className="mb-3">
            <div className="truncate text-sm font-medium text-stone-100">{user?.full_name}</div>
            <div className="truncate text-xs text-stone-400">{user?.email}</div>
            <span className="mt-1.5 inline-block rounded bg-stone-900 px-2 py-0.5 font-mono text-[11px] uppercase tracking-wider text-teal-300 ring-1 ring-stone-700">
              {user?.role.replaceAll("_", " ")}
            </span>
          </div>
          <button
            type="button"
            onClick={logout}
            className="flex w-full items-center justify-center gap-2 rounded-lg border border-stone-700 px-3 py-2 text-xs font-medium text-stone-300 transition hover:bg-stone-900 hover:text-white"
          >
            <LogOut className="h-3.5 w-3.5" />
            Sign Out
          </button>
        </div>
      </aside>

      <main className="flex-1 overflow-y-auto p-6 lg:p-8">
        <Outlet />
      </main>
    </div>
  );
}
