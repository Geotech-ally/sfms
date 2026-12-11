import {
  BarChart3,
  Building2,
  CreditCard,
  FileSpreadsheet,
  LogOut,
  Menu,
  PieChart,
  Receipt,
  ShieldCheck,
  Users,
  Wallet,
} from "lucide-react";
import React, { useState } from "react";
import { Link, useLocation } from "react-router-dom";

import { useAuth } from "../lib/auth";

export function StatCard({
  label,
  value,
  sublabel,
}: {
  label: string;
  value: string;
  sublabel?: string;
}) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <p className="text-xs font-medium uppercase tracking-wider text-slate-500">{label}</p>
      <p className="mt-2 text-2xl font-semibold text-slate-900">{value}</p>
      {sublabel ? <p className="mt-1 text-xs text-slate-500">{sublabel}</p> : null}
    </div>
  );
}

export function EmptyState({ title, description }: { title: string; description: string }) {
  return (
    <div className="rounded-xl border border-dashed border-slate-300 bg-white p-10 text-center">
      <p className="text-sm font-semibold text-slate-800">{title}</p>
      <p className="mt-1 text-sm text-slate-500">{description}</p>
    </div>
  );
}

const NAV_ITEMS = [
  { to: "/school/students", label: "Students", icon: Users, permission: "students.view" },
  { to: "/school/users/invite", label: "Invite User", icon: Users, permission: "roles.assign" },
  { to: "/finance/fees", label: "Fee Invoices", icon: FileSpreadsheet, permission: "fees.view" },
  { to: "/finance/payments", label: "Payments & Receipts", icon: CreditCard, permission: "payments.view" },
  { to: "/finance/accounting", label: "General Ledger", icon: Building2, permission: "accounting.view" },
  { to: "/finance/expenses", label: "Expenses & Approvals", icon: Receipt, permission: "expenses.view" },
  { to: "/finance/budgets", label: "Budgets", icon: PieChart, permission: "budgets.view" },
  { to: "/finance/reports", label: "Reports & Exports", icon: BarChart3, permission: "reports.financial.view" },
  { to: "/parent", label: "Parent Portal", icon: ShieldCheck, permission: "dashboard.parent.view" },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const { user, activeSchoolId, activeMembership, platformPermissions, hasPermission, selectSchool, logout } = useAuth();
  const location = useLocation();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [schoolSwitchError, setSchoolSwitchError] = useState("");
  const [logoutError, setLogoutError] = useState("");
  const dashboardPath = activeMembership
    ? `/dashboard/${activeMembership.dashboard_key}`
    : "/platform";
  const dashboardLabel = activeMembership
    ? `${activeMembership.role_name} Dashboard`
    : "Platform Dashboard";
  const dashboardIcon = activeMembership?.dashboard_key === "accountant"
    ? Building2
    : activeMembership?.dashboard_key === "parent"
      ? ShieldCheck
      : activeMembership?.dashboard_key === "teacher" || activeMembership?.dashboard_key === "deputy"
        ? Users
        : Wallet;
  const navigation = [
    { to: dashboardPath, label: dashboardLabel, icon: dashboardIcon },
    ...NAV_ITEMS.filter((item) => hasPermission(item.permission)),
    ...(platformPermissions.includes("platform.usage.view") ||
    platformPermissions.includes("platform.subscriptions.manage")
      ? [{ to: "/platform", label: "Platform Administration", icon: ShieldCheck }]
      : []),
  ];

  return (
    <div className="flex min-h-screen bg-slate-50">
      <aside
        className={`fixed inset-y-0 left-0 z-30 w-64 border-r border-slate-200 bg-white transition-transform lg:static lg:translate-x-0 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex h-16 items-center border-b border-slate-200 px-6">
          <span className="text-base font-bold tracking-tight text-emerald-700">SFMS Kenya</span>
        </div>
        <nav className="space-y-1 p-4">
          {navigation.map((item) => {
            const Icon = item.icon;
            const active = location.pathname === item.to;
            return (
              <Link
                key={item.to}
                to={item.to}
                onClick={() => setSidebarOpen(false)}
                className={`flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium ${
                  active
                    ? "bg-emerald-50 text-emerald-700"
                    : "text-slate-700 hover:bg-slate-100"
                }`}
              >
                <Icon className="h-4 w-4" />
                {item.label}
              </Link>
            );
          })}
        </nav>
      </aside>

      <div className="flex flex-1 flex-col">
        <header className="flex h-16 items-center justify-between border-b border-slate-200 bg-white px-4 lg:px-8">
          <button
            type="button"
            className="rounded-md p-2 text-slate-600 lg:hidden"
            onClick={() => setSidebarOpen(!sidebarOpen)}
            aria-label="Toggle navigation"
          >
            <Menu className="h-5 w-5" />
          </button>

          <div className="flex items-center gap-4">
            {user && user.memberships.length > 0 ? (
              <select
                value={activeSchoolId || ""}
                onChange={(e) => {
                  setSchoolSwitchError("");
                  void selectSchool(e.target.value).catch((error: Error) =>
                    setSchoolSwitchError(error.message),
                  );
                }}
                aria-label="Active School"
                className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-800"
              >
                {user.memberships.map((m) => (
                  <option key={m.school_id} value={m.school_id}>
                    {m.school_name} ({m.role})
                  </option>
                ))}
              </select>
            ) : null}
            {schoolSwitchError ? (
              <span className="text-xs text-red-600" role="alert">{schoolSwitchError}</span>
            ) : null}
          </div>

          <div className="flex items-center gap-4">
            <span className="text-sm text-slate-600">{user?.full_name || user?.email}</span>
            <Link
              to="/settings/password"
              className="text-xs font-medium text-slate-600 hover:text-emerald-700"
            >
              Change password
            </Link>
            <button
              type="button"
              onClick={() => {
                setLogoutError("");
                void logout().catch((error: Error) => setLogoutError(error.message));
              }}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
            >
              <LogOut className="h-3.5 w-3.5" />
              Sign out
            </button>
          </div>
          {logoutError ? (
            <span className="text-xs text-red-600" role="alert">{logoutError}</span>
          ) : null}
        </header>

        <main className="flex-1 p-4 lg:p-8">{children}</main>
      </div>
    </div>
  );
}
