import { useQuery } from "@tanstack/react-query";

import { EmptyState } from "../components/Layout";
import { apiFetch } from "../lib/api";

interface SchoolSubRow {
  id: string;
  school_name: string;
  plan_name: string;
  billing_cycle: string;
  status: string;
  current_period_end: string;
}

export default function PlatformAdminPage() {
  const { data, isLoading, error } = useQuery<{ results: SchoolSubRow[] }>({
    queryKey: ["platform", "subscriptions"],
    queryFn: () => apiFetch<{ results: SchoolSubRow[] }>("/subscriptions/school-subscriptions/"),
    retry: false,
  });

  const subs = data?.results || [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">SaaS Platform Administration</h1>
        <p className="text-sm text-slate-500">
          Manage school tenants, subscription plans, and lifecycle status.
        </p>
      </div>

      {isLoading ? (
        <p className="text-sm text-slate-500">Loading school subscriptions...</p>
      ) : error ? (
        <EmptyState
          title="Platform administrator access required"
          description="Only verified platform administrators can view SaaS-wide subscriptions."
        />
      ) : subs.length === 0 ? (
        <EmptyState
          title="No school subscriptions yet"
          description="Register a school and assign a subscription plan to begin onboarding."
        />
      ) : (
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
      )}
    </div>
  );
}
