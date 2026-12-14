import { useQuery } from "@tanstack/react-query";
import {
  Bell,
  Building2,
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  FileSignature,
  GraduationCap,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquareMore,
  Moon,
  ShieldCheck,
  Sun,
  X,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { apiFetch } from "../lib/api";
import { hasPermission } from "../lib/permissions";
import type { NotificationItem } from "../types/api";

const NAV_ITEMS = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/colleges", label: "Colleges 360", icon: Building2 },
  { to: "/mous", label: "MoU Agreements", icon: FileSignature },
  { to: "/enquiries", label: "Enquiries", icon: MessageSquareMore },
  { to: "/events", label: "Events & Rosters", icon: CalendarDays },
  { to: "/students", label: "Students", icon: GraduationCap },
  { to: "/notifications", label: "Notifications", icon: Bell },
];

const ROUTE_TITLES: Record<string, string> = {
  "/": "Dashboard",
  "/colleges": "Colleges 360",
  "/mous": "MoU Agreements",
  "/enquiries": "Enquiries",
  "/events": "Events & Rosters",
  "/students": "Students",
  "/notifications": "Notifications",
  "/admin": "Governance",
};

export function Layout() {
  const { user, logout } = useAuth();
  const location = useLocation();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [darkMode, setDarkMode] = useState(() => localStorage.getItem("ccrm_theme") === "dark");

  useEffect(() => {
    document.documentElement.classList.toggle("dark", darkMode);
    localStorage.setItem("ccrm_theme", darkMode ? "dark" : "light");
  }, [darkMode]);

  useEffect(() => {
    setMobileOpen(false);
  }, [location.pathname]);

  const { data: notifData } = useQuery({
    queryKey: ["notifications", "unread-badge"],
    queryFn: () =>
      apiFetch<{ items: NotificationItem[]; total: number; unread_count: number }>(
        "/notifications?unread_only=true&limit=1"
      ),
    refetchInterval: 30_000,
  });

  const unreadCount = notifData?.unread_count ?? 0;
  const canViewGovernance =
    hasPermission(user?.role, "users:list") || hasPermission(user?.role, "audit:read");
  const navItems = canViewGovernance
    ? [
        ...NAV_ITEMS,
        {
          to: "/admin",
          label: hasPermission(user?.role, "audit:read") ? "Governance" : "Team Directory",
          icon: ShieldCheck,
        },
      ]
    : NAV_ITEMS;

  const currentLabel = ROUTE_TITLES[location.pathname] ?? "Workspace";

  function renderSidebarContent(isMobileDrawer: boolean) {
    const showLabels = isMobileDrawer || !collapsed;
    return (
      <>
        <div className="flex items-center justify-between border-b border-stone-800 px-4 py-5">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-teal-700 font-mono text-sm font-bold text-white">
              CR
            </div>
            {showLabels && (
              <div>
                <div className="text-sm font-bold tracking-tight text-stone-50">CCRM Workspace</div>
                <div className="text-xs text-stone-300">College Corporate CRM</div>
              </div>
            )}
          </div>
          {isMobileDrawer && (
            <button
              type="button"
              onClick={() => setMobileOpen(false)}
              className="rounded p-1 text-stone-300 hover:text-white"
              aria-label="Close navigation menu"
            >
              <X className="h-5 w-5" />
            </button>
          )}
        </div>

        <nav className="flex-1 space-y-1 px-3 py-4">
          {navItems.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              title={label}
              className={({ isActive }) =>
                `flex items-center justify-between rounded-lg px-3 py-2.5 text-sm font-medium transition-colors duration-150 ${
                  isActive
                    ? "bg-teal-700 text-white"
                    : "text-stone-300 hover:bg-stone-900 hover:text-stone-50"
                }`
              }
            >
              <span className="flex items-center gap-3">
                <Icon className="h-4 w-4 shrink-0" />
                {showLabels && <span>{label}</span>}
              </span>
              {showLabels && to === "/notifications" && unreadCount > 0 && (
                <span className="rounded-full bg-amber-600 px-2 py-0.5 font-mono text-[11px] font-semibold text-white">
                  {unreadCount}
                </span>
              )}
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-stone-800 p-4">
          {showLabels && (
            <div className="mb-3">
              <div className="truncate text-sm font-medium text-stone-100">{user?.full_name}</div>
              <div className="truncate text-xs text-stone-300">{user?.email}</div>
              <div className="mt-2 flex flex-wrap gap-1.5">
                <span className="inline-block rounded bg-stone-900 px-2 py-0.5 font-mono text-[11px] uppercase tracking-wider text-teal-300 ring-1 ring-stone-700">
                  {user?.role.replaceAll("_", " ")}
                </span>
                {user?.region_scope && (
                  <span className="inline-block rounded bg-stone-900 px-2 py-0.5 font-mono text-[11px] text-stone-200 ring-1 ring-stone-700">
                    {user.region_scope}
                  </span>
                )}
                {user?.role === "viewer" && (
                  <span className="inline-block rounded bg-amber-950 px-2 py-0.5 font-mono text-[11px] text-amber-200 ring-1 ring-amber-800">
                    Read Only
                  </span>
                )}
              </div>
            </div>
          )}
          <div className="flex items-center justify-between gap-2">
            <button
              type="button"
              onClick={logout}
              className="inline-flex items-center gap-2 py-1 text-xs font-medium text-stone-300 transition-colors duration-150 hover:text-white hover:underline underline-offset-4"
            >
              <LogOut className="h-3.5 w-3.5 shrink-0" />
              {showLabels && <span>Sign out</span>}
            </button>
            {!isMobileDrawer && (
              <button
                type="button"
                onClick={() => setCollapsed((v) => !v)}
                className="rounded p-1 text-stone-400 hover:bg-stone-900 hover:text-white"
                aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              >
                {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
              </button>
            )}
          </div>
        </div>
      </>
    );
  }

  return (
    <div className="flex min-h-screen bg-stone-50">
      {/* Desktop Sidebar */}
      <aside
        className={`print:hidden hidden md:flex flex-col border-r border-stone-800 bg-stone-950 text-stone-100 transition-[width] duration-150 ${
          collapsed ? "w-16" : "w-64"
        }`}
      >
        {renderSidebarContent(false)}
      </aside>

      {/* Mobile Slide-Out Drawer */}
      {mobileOpen && (
        <div className="print:hidden fixed inset-0 z-40 flex md:hidden">
          <div
            className="fixed inset-0 bg-stone-950/60"
            onClick={() => setMobileOpen(false)}
          />
          <aside className="relative z-50 flex w-64 flex-col bg-stone-950 text-stone-100 shadow-xl">
            {renderSidebarContent(true)}
          </aside>
        </div>
      )}

      <div className="flex flex-1 flex-col overflow-x-hidden">
        {/* Top Utility Bar with Mobile Hamburger, Breadcrumbs, and Theme Switch */}
        <header className="print:hidden flex items-center justify-between border-b border-stone-200 bg-white px-6 py-3 lg:px-10">
          <div className="flex items-center gap-3 text-xs text-stone-600">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="rounded-lg border border-stone-200 p-1.5 text-stone-700 md:hidden"
              aria-label="Open navigation menu"
            >
              <Menu className="h-4 w-4" />
            </button>
            <Link to="/" className="font-medium hover:text-stone-900 hover:underline underline-offset-4">
              Observatory
            </Link>
            {location.pathname !== "/" && (
              <>
                <span>/</span>
                <span className="font-semibold text-stone-900">{currentLabel}</span>
              </>
            )}
          </div>

          <div className="flex items-center gap-4">
            <Link
              to="/notifications"
              className="relative text-stone-600 hover:text-stone-900"
              aria-label="Notifications"
            >
              <Bell className="h-4 w-4" />
              {unreadCount > 0 && (
                <span className="absolute -right-1.5 -top-1.5 rounded-full bg-amber-600 px-1 font-mono text-[10px] font-bold text-white">
                  {unreadCount}
                </span>
              )}
            </Link>
            <button
              type="button"
              onClick={() => setDarkMode((v) => !v)}
              className="inline-flex items-center gap-1.5 text-xs font-medium text-stone-700 hover:text-stone-950"
              aria-label="Toggle light or dark theme"
            >
              {darkMode ? <Sun className="h-4 w-4 text-amber-400" /> : <Moon className="h-4 w-4" />}
              <span className="hidden sm:inline">{darkMode ? "Light" : "Dark"}</span>
            </button>
          </div>
        </header>

        <main className="flex-1 overflow-y-auto px-6 py-8 lg:px-10">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
