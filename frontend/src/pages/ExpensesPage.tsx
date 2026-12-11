import { useQuery } from "@tanstack/react-query";

import { EmptyState } from "../components/Layout";
import { apiFetch } from "../lib/api";
import { useAuth } from "../lib/auth";

interface ExpenseRow {
  id: string;
  reference: string;
  category_name: string;
  description: string;
  amount: string;
  expense_date: string;
  status: string;
  initiated_by_name: string;
}

export default function ExpensesPage() {
  const { activeSchoolId } = useAuth();
  const { data, isLoading } = useQuery<{ results: ExpenseRow[] }>({
    queryKey: ["expenses", activeSchoolId],
    queryFn: () => apiFetch<{ results: ExpenseRow[] }>("/expenses/requests/"),
    enabled: Boolean(activeSchoolId),
  });

  const expenses = data?.results || [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">Expenses & Approvals</h1>
        <p className="text-sm text-slate-500">
          Maker-checker controlled school expenditure requests and supplier disbursements.
        </p>
      </div>

      {isLoading ? (
        <p className="text-sm text-slate-500">Loading expense requests...</p>
      ) : expenses.length === 0 ? (
        <EmptyState
          title="No expense requests submitted"
          description="Submitted departmental and supplier expense requests will appear here for approval."
        />
      ) : (
        <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Reference</th>
                <th className="px-4 py-3">Category</th>
                <th className="px-4 py-3">Initiator</th>
                <th className="px-4 py-3 text-right">Amount</th>
                <th className="px-4 py-3">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {expenses.map((e) => (
                <tr key={e.id}>
                  <td className="px-4 py-3 font-medium text-slate-900">{e.reference}</td>
                  <td className="px-4 py-3 text-slate-700">{e.category_name}</td>
                  <td className="px-4 py-3 text-slate-600">{e.initiated_by_name}</td>
                  <td className="px-4 py-3 text-right text-slate-900">{e.amount}</td>
                  <td className="px-4 py-3 text-slate-600">{e.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
