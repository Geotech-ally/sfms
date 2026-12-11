import { useQuery } from "@tanstack/react-query";

import { EmptyState } from "../components/Layout";
import { apiFetch } from "../lib/api";
import { useAuth } from "../lib/auth";

interface PaymentRow {
  id: string;
  channel: string;
  amount: string;
  external_reference: string;
  payment_date: string;
  status: string;
  receipt?: { receipt_number: string };
}

export default function PaymentsPage() {
  const { activeSchoolId } = useAuth();
  const { data, isLoading } = useQuery<{ results: PaymentRow[] }>({
    queryKey: ["payments", activeSchoolId],
    queryFn: () => apiFetch<{ results: PaymentRow[] }>("/payments/"),
    enabled: Boolean(activeSchoolId),
  });

  const payments = data?.results || [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">Payments & Receipts</h1>
        <p className="text-sm text-slate-500">
          Verified M-Pesa, bank, and cash collections with sequential receipts.
        </p>
      </div>

      {isLoading ? (
        <p className="text-sm text-slate-500">Loading payments...</p>
      ) : payments.length === 0 ? (
        <EmptyState
          title="No payments recorded"
          description="Record M-Pesa, bank deposit, or cash payments to issue receipts and allocate to invoices."
        />
      ) : (
        <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Receipt No.</th>
                <th className="px-4 py-3">External Ref</th>
                <th className="px-4 py-3">Channel</th>
                <th className="px-4 py-3 text-right">Amount</th>
                <th className="px-4 py-3">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {payments.map((p) => (
                <tr key={p.id}>
                  <td className="px-4 py-3 font-medium text-slate-900">
                    {p.receipt?.receipt_number || "Pending"}
                  </td>
                  <td className="px-4 py-3 text-slate-700">{p.external_reference}</td>
                  <td className="px-4 py-3 text-slate-600">{p.channel}</td>
                  <td className="px-4 py-3 text-right text-slate-900">{p.amount}</td>
                  <td className="px-4 py-3 text-slate-600">{p.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
