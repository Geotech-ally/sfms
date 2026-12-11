import { useQuery } from "@tanstack/react-query";

import { EmptyState } from "../components/Layout";
import { apiFetch } from "../lib/api";
import { useAuth } from "../lib/auth";

interface BudgetRow {
  id: string;
  name: string;
  status: string;
  created_at: string;
}

export default function BudgetsPage() {
  const { activeSchoolId } = useAuth();
  const { data, isLoading } = useQuery<{ results: BudgetRow[] }>({
    queryKey: ["budgets", activeSchoolId],
    queryFn: () => apiFetch<{ results: BudgetRow[] }>("/budgets/plans/"),
    enabled: Boolean(activeSchoolId),
  });

  const budgets = data?.results || [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">Budgets & Utilization</h1>
        <p className="text-sm text-slate-500">
          Annual, termly, and departmental budgets with revision audit trails.
        </p>
      </div>

      {isLoading ? (
        <p className="text-sm text-slate-500">Loading budgets...</p>
      ) : budgets.length === 0 ? (
        <EmptyState
          title="No budgets configured"
          description="Create an annual or termly budget plan to track expenditure variance."
        />
      ) : (
        <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Budget Name</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Created</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {budgets.map((b) => (
                <tr key={b.id}>
                  <td className="px-4 py-3 font-medium text-slate-900">{b.name}</td>
                  <td className="px-4 py-3 text-slate-600">{b.status}</td>
                  <td className="px-4 py-3 text-slate-500">{b.created_at}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
