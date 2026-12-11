import { useQuery } from "@tanstack/react-query";

import { StatCard } from "../components/Layout";
import { apiFetch } from "../lib/api";
import { useAuth } from "../lib/auth";

export default function ReportsPage() {
  const { activeSchoolId } = useAuth();

  const { data: incomeStmt } = useQuery<{
    total_income: string;
    total_expenses: string;
    net_surplus_or_deficit: string;
  }>({
    queryKey: ["reporting", "income-statement", activeSchoolId],
    queryFn: () => apiFetch("/reporting/income-statement/"),
    enabled: Boolean(activeSchoolId),
  });

  const { data: balanceSheet } = useQuery<{
    total_assets: string;
    total_liabilities: string;
    total_equity: string;
  }>({
    queryKey: ["reporting", "balance-sheet", activeSchoolId],
    queryFn: () => apiFetch("/reporting/balance-sheet/"),
    enabled: Boolean(activeSchoolId),
  });

  const { data: cashFlow } = useQuery<{
    operating_cash_inflows: string;
    operating_cash_outflows: string;
    net_cash_flow: string;
  }>({
    queryKey: ["reporting", "cash-flow", activeSchoolId],
    queryFn: () => apiFetch("/reporting/cash-flow/"),
    enabled: Boolean(activeSchoolId),
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">Financial Reports & Exports</h1>
          <p className="text-sm text-slate-500">
            Authoritative statements derived from posted ledger entries.
          </p>
        </div>
        <div className="flex gap-2">
          <a
            href="/api/v1/reporting/trial-balance/export/?export_format=csv"
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Export CSV
          </a>
          <a
            href="/api/v1/reporting/trial-balance/export/?export_format=xlsx"
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Export Excel
          </a>
          <a
            href="/api/v1/reporting/trial-balance/export/?export_format=pdf"
            className="rounded-lg bg-emerald-700 px-3 py-2 text-xs font-medium text-white hover:bg-emerald-800"
          >
            Export PDF
          </a>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-3">
        <StatCard
          label="Net Surplus / Deficit"
          value={incomeStmt?.net_surplus_or_deficit ?? "0.0000"}
          sublabel={`Income ${incomeStmt?.total_income ?? "0"} / Expenses ${incomeStmt?.total_expenses ?? "0"}`}
        />
        <StatCard
          label="Total Assets"
          value={balanceSheet?.total_assets ?? "0.0000"}
          sublabel={`Liabilities ${balanceSheet?.total_liabilities ?? "0"} / Equity ${balanceSheet?.total_equity ?? "0"}`}
        />
        <StatCard
          label="Net Cash Flow"
          value={cashFlow?.net_cash_flow ?? "0.0000"}
          sublabel={`Inflows ${cashFlow?.operating_cash_inflows ?? "0"} / Outflows ${cashFlow?.operating_cash_outflows ?? "0"}`}
        />
      </div>
    </div>
  );
}
