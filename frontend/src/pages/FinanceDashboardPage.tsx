import { useQuery } from "@tanstack/react-query";

import { EmptyState, StatCard } from "../components/Layout";
import { apiFetch } from "../lib/api";
import { useAuth } from "../lib/auth";

interface DashboardKPIResponse {
  school_id: string;
  currency: string;
  total_fees_invoiced: string;
  total_fees_collected: string;
  outstanding_balances: string;
  total_expenditure: string;
  recent_transactions: Array<{
    id: string;
    channel: string;
    amount: string;
    external_reference: string;
    payment_date: string;
  }>;
}

export default function FinanceDashboardPage() {
  const { activeSchoolId } = useAuth();
  const { data, isLoading, error } = useQuery<DashboardKPIResponse>({
    queryKey: ["reporting", "dashboard", activeSchoolId],
    queryFn: () => apiFetch<DashboardKPIResponse>("/reporting/dashboard/"),
    enabled: Boolean(activeSchoolId),
  });

  if (!activeSchoolId) {
    return (
      <EmptyState
        title="No active school selected"
        description="Select a school membership from the top bar to view financial indicators."
      />
    );
  }

  if (isLoading) return <p className="text-sm text-slate-500">Loading financial indicators...</p>;
  if (error) return <p className="text-sm text-red-600">Unable to load dashboard KPIs.</p>;
  if (!data) return null;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">Financial Overview</h1>
        <p className="text-sm text-slate-500">
          Verified balances computed from posted backend records ({data.currency}).
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Total Fees Invoiced" value={`${data.currency} ${data.total_fees_invoiced}`} />
        <StatCard label="Total Fees Collected" value={`${data.currency} ${data.total_fees_collected}`} />
        <StatCard label="Outstanding Balances" value={`${data.currency} ${data.outstanding_balances}`} />
        <StatCard label="Total Expenditure" value={`${data.currency} ${data.total_expenditure}`} />
      </div>

      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <h2 className="text-base font-semibold text-slate-900">Recent Verified Payments</h2>
        {data.recent_transactions.length === 0 ? (
          <div className="mt-4">
            <EmptyState
              title="No verified payments yet"
              description="Recorded M-Pesa, bank, and cash payments will appear here."
            />
          </div>
        ) : (
          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 text-xs uppercase text-slate-500">
                <tr>
                  <th className="py-2 pr-4">Reference</th>
                  <th className="py-2 pr-4">Channel</th>
                  <th className="py-2 pr-4">Amount</th>
                  <th className="py-2">Date</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.recent_transactions.map((tx) => (
                  <tr key={tx.id}>
                    <td className="py-2.5 pr-4 font-medium text-slate-900">{tx.external_reference}</td>
                    <td className="py-2.5 pr-4 text-slate-600">{tx.channel}</td>
                    <td className="py-2.5 pr-4 text-slate-900">
                      {data.currency} {tx.amount}
                    </td>
                    <td className="py-2.5 text-slate-500">{tx.payment_date}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
