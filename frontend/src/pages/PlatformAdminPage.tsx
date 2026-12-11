import { useQuery } from "@tanstack/react-query";

import { EmptyState } from "../components/Layout";
import { apiFetch } from "../lib/api";
import { useAuth } from "../lib/auth";

interface SchoolSubRow {
  id: string;
  school_name: string;
  plan_name: string;
  billing_cycle: string;
  status: string;
  current_period_end: string;
}

interface PlatformDashboard {
  metrics: Array<{ label: string; value: string }>;
}

export default function PlatformAdminPage() {
  const { platformPermissions } = useAuth();
  const canManageSubscriptions = platformPermissions.includes("platform.subscriptions.manage");
  const dashboard = useQuery<PlatformDashboard>({
    queryKey: ["platform", "dashboard"],
    queryFn: () => apiFetch<PlatformDashboard>("/reporting/platform-dashboard/"),
    enabled: platformPermissions.includes("platform.usage.view"),
    retry: false,
  });
  const { data, isLoading, error } = useQuery<{ results: SchoolSubRow[] }>({
    queryKey: ["platform", "subscriptions"],
    queryFn: () => apiFetch<{ results: SchoolSubRow[] }>("/subscriptions/school-subscriptions/"),
    enabled: canManageSubscriptions,
    retry: false,
  });

  const subs = data?.results || [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">SaaS Platform Administration</h1>
        <p className="text-sm text-slate-500">
          Platform usage and authorized tenant administration.
        </p>
      </div>

      {dashboard.isLoading ? (
        <p className="text-sm text-slate-500">Loading platform metrics...</p>
      ) : dashboard.error ? (
        <EmptyState title="Platform metrics unavailable" description="Your account may not have platform usage access." />
      ) : dashboard.data ? (
        <section className="grid gap-4 sm:grid-cols-3">
          {dashboard.data.metrics.map((metric) => (
            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm" key={metric.label}>
              <p className="text-xs font-medium uppercase tracking-wider text-slate-500">{metric.label}</p>
              <p className="mt-2 text-2xl font-semibold text-slate-900">{metric.value}</p>
            </div>
          ))}
        </section>
      ) : null}

      {canManageSubscriptions && isLoading ? (
        <p className="text-sm text-slate-500">Loading school subscriptions...</p>
      ) : canManageSubscriptions && error ? (
        <EmptyState
          title="Platform administrator access required"
          description="Only verified platform administrators can view SaaS-wide subscriptions."
        />
      ) : canManageSubscriptions && subs.length === 0 ? (
        <EmptyState
          title="No school subscriptions yet"
          description="Register a school and assign a subscription plan to begin onboarding."
        />
      ) : canManageSubscriptions ? (
        <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">School</th>
                <th className="px-4 py-3">Plan</th>
                <th className="px-4 py-3">Cycle</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Period End</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {subs.map((s) => (
                <tr key={s.id}>
                  <td className="px-4 py-3 font-medium text-slate-900">{s.school_name}</td>
                  <td className="px-4 py-3 text-slate-700">{s.plan_name}</td>
                  <td className="px-4 py-3 text-slate-600">{s.billing_cycle}</td>
                  <td className="px-4 py-3 text-slate-600">{s.status}</td>
                  <td className="px-4 py-3 text-slate-500">{s.current_period_end}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </div>
  );
}
