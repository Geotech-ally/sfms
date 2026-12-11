import { useQuery } from "@tanstack/react-query";

import { EmptyState } from "../components/Layout";
import { apiFetch } from "../lib/api";
import { useAuth } from "../lib/auth";

interface TrialBalanceResponse {
  rows: Array<{
    account_id: string;
    account_code: string;
    account_name: string;
    account_type: string;
    total_debit: string;
    total_credit: string;
  }>;
  total_debits: string;
  total_credits: string;
  is_balanced: boolean;
}

export default function AccountingPage() {
  const { activeSchoolId } = useAuth();
  const { data, isLoading } = useQuery<TrialBalanceResponse>({
    queryKey: ["accounting", "trial-balance", activeSchoolId],
    queryFn: () => apiFetch<TrialBalanceResponse>("/accounting/trial-balance/"),
    enabled: Boolean(activeSchoolId),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">Trial Balance & General Ledger</h1>
        <p className="text-sm text-slate-500">
          Derived strictly from posted double-entry journal entries.
        </p>
      </div>

      {isLoading ? (
        <p className="text-sm text-slate-500">Loading trial balance...</p>
      ) : !data || data.rows.length === 0 ? (
        <EmptyState
          title="No posted journal entries"
          description="Configure your Chart of Accounts and post verified transactions to view the Trial Balance."
        />
      ) : (
        <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Code</th>
                <th className="px-4 py-3">Account</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3 text-right">Debit</th>
                <th className="px-4 py-3 text-right">Credit</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.rows.map((r) => (
                <tr key={r.account_id}>
                  <td className="px-4 py-3 font-mono text-slate-700">{r.account_code}</td>
                  <td className="px-4 py-3 font-medium text-slate-900">{r.account_name}</td>
                  <td className="px-4 py-3 text-slate-600">{r.account_type}</td>
                  <td className="px-4 py-3 text-right text-slate-900">{r.total_debit}</td>
                  <td className="px-4 py-3 text-right text-slate-900">{r.total_credit}</td>
                </tr>
              ))}
            </tbody>
            <tfoot className="border-t-2 border-slate-200 bg-slate-50 font-semibold">
              <tr>
                <td colSpan={3} className="px-4 py-3 text-slate-900">
                  Totals ({data.is_balanced ? "Balanced" : "Out of Balance"})
                </td>
                <td className="px-4 py-3 text-right text-slate-900">{data.total_debits}</td>
                <td className="px-4 py-3 text-right text-slate-900">{data.total_credits}</td>
              </tr>
            </tfoot>
          </table>
        </div>
      )}
    </div>
  );
}
