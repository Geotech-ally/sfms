import { lazy, Suspense } from "react";
import { useQuery } from "@tanstack/react-query";

import { EmptyState, StatCard } from "../components/Layout";
import { apiFetch } from "../lib/api";
import { useAuth } from "../lib/auth";

const DashboardChartCard = lazy(() =>
  import("../components/DashboardCharts").then((module) => ({
    default: module.DashboardChartCard,
  })),
);

interface DashboardResponse {
  school_id: string;
  school_name: string;
  currency: string;
  role: string;
  dashboard_key: string;
  metrics: Array<{ label: string; value: string; currency?: string }>;
  recent_activity: Array<Record<string, string | number | null>>;
  alerts: Array<{ label: string; count: number }>;
  charts: Array<{
    title: string;
    series: Array<{
      name: string;
      data: Array<{ label: string; value: string | number }>;
    }>;
  }>;
}

const DASHBOARD_TITLES: Record<string, string> = {
  principal: "Principal Dashboard",
  deputy: "Deputy Principal Dashboard",
  bursar: "Finance Officer Dashboard",
  accountant: "Accountant Dashboard",
  cashier: "Cashier Dashboard",
  teacher: "Teacher Dashboard",
  parent: "Parent / Guardian Dashboard",
  school_admin: "School Administration Dashboard",
  auditor: "Audit Dashboard",
};

function ActivityTable({ rows }: { rows: DashboardResponse["recent_activity"] }) {
  if (!rows.length) {
    return (
      <EmptyState
        title="No recent activity"
        description="Activity will appear here as it is recorded in the system."
      />
    );
  }
  const columns = Object.keys(rows[0]);
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead className="border-b border-slate-200 text-xs uppercase text-slate-500">
          <tr>{columns.map((column) => <th className="py-2 pr-4" key={column}>{column.split("_").join(" ")}</th>)}</tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map((row, index) => (
            <tr key={index}>
              {columns.map((column) => (
                <td className="py-2.5 pr-4 text-slate-700" key={column}>
                  {String(row[column] ?? "—")}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function RoleDashboardPage({ dashboardKey }: { dashboardKey: string }) {
  const { activeSchoolId, activeMembership, hasPermission } = useAuth();
  const expectedPermission = `dashboard.${dashboardKey}.view`;
  const authorized =
    activeMembership?.dashboard_key === dashboardKey && hasPermission(expectedPermission);
  const { data, isLoading, error } = useQuery<DashboardResponse>({
    queryKey: ["reporting", "role-dashboard", activeSchoolId, dashboardKey],
    queryFn: () => apiFetch<DashboardResponse>(`/reporting/dashboard/${dashboardKey}/`),
    enabled: Boolean(activeSchoolId && authorized),
  });

  if (!authorized) {
    return (
      <EmptyState
        title="Dashboard unavailable"
        description="Your active school role does not grant access to this dashboard."
      />
    );
  }
  if (!activeSchoolId) {
    return <EmptyState title="No active school" description="Select an authorized school membership." />;
  }
  if (isLoading) return <p className="text-sm text-slate-500">Loading dashboard...</p>;
  if (error || !data) {
    return <p className="text-sm text-red-600">Unable to load role dashboard. Check your access and try again.</p>;
  }

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-semibold text-slate-900">
          {DASHBOARD_TITLES[dashboardKey] || "School Dashboard"}
        </h1>
        <p className="text-sm text-slate-500">
          {data.school_name} · {activeMembership.role_name}
        </p>
      </header>

      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {data.metrics.map((metric) => (
          <StatCard
            key={metric.label}
            label={metric.label}
            value={`${metric.currency || ""}${metric.currency ? " " : ""}${metric.value}`}
          />
        ))}
      </section>

      {data.alerts.length > 0 ? (
        <section className="space-y-3">
          <h2 className="text-base font-semibold text-slate-900">Items requiring attention</h2>
          <div className="grid gap-3 sm:grid-cols-2">
            {data.alerts.map((alert) => (
              <StatCard key={alert.label} label={alert.label} value={String(alert.count)} />
            ))}
          </div>
        </section>
      ) : null}

      {data.charts.map((chart) => (
        <Suspense fallback={<p className="text-sm text-slate-500" key={chart.title}>Loading chart...</p>}>
          <DashboardChartCard chart={chart} key={chart.title} />
        </Suspense>
      ))}

      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <h2 className="mb-4 text-base font-semibold text-slate-900">Recent role activity</h2>
        <ActivityTable rows={data.recent_activity} />
      </section>
    </div>
  );
}
