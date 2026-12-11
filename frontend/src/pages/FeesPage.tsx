import { useQuery } from "@tanstack/react-query";

import { EmptyState } from "../components/Layout";
import { apiFetch } from "../lib/api";
import { useAuth } from "../lib/auth";

interface InvoiceRow {
  id: string;
  invoice_number: string;
  student_admission_number: string;
  issue_date: string;
  total_amount: string;
  status: string;
}

export default function FeesPage() {
  const { activeSchoolId } = useAuth();
  const { data, isLoading } = useQuery<{ results: InvoiceRow[] }>({
    queryKey: ["fees", "invoices", activeSchoolId],
    queryFn: () => apiFetch<{ results: InvoiceRow[] }>("/fees/invoices/"),
    enabled: Boolean(activeSchoolId),
  });

  const invoices = data?.results || [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">Student Fee Invoices</h1>
        <p className="text-sm text-slate-500">
          Historical-preserving termly student invoices generated from school fee structures.
        </p>
      </div>

      {isLoading ? (
        <p className="text-sm text-slate-500">Loading invoices...</p>
      ) : invoices.length === 0 ? (
        <EmptyState
          title="No student invoices issued"
          description="Configure fee structures and generate term invoices for enrolled students."
        />
      ) : (
        <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Invoice No.</th>
                <th className="px-4 py-3">Student Adm</th>
                <th className="px-4 py-3">Issue Date</th>
                <th className="px-4 py-3 text-right">Amount</th>
                <th className="px-4 py-3">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {invoices.map((inv) => (
                <tr key={inv.id}>
                  <td className="px-4 py-3 font-medium text-slate-900">{inv.invoice_number}</td>
                  <td className="px-4 py-3 text-slate-700">{inv.student_admission_number}</td>
                  <td className="px-4 py-3 text-slate-600">{inv.issue_date}</td>
                  <td className="px-4 py-3 text-right text-slate-900">{inv.total_amount}</td>
                  <td className="px-4 py-3 text-slate-600">{inv.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
