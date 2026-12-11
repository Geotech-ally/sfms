import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { EmptyState } from "./Layout";

export interface DashboardChart {
  title: string;
  series: Array<{
    name: string;
    data: Array<{ label: string; value: string | number }>;
  }>;
}

export function DashboardChartCard({ chart }: { chart: DashboardChart }) {
  const series = chart.series[0];
  if (!series || !series.data.length) {
    return (
      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <h2 className="mb-4 text-base font-semibold text-slate-900">{chart.title}</h2>
        <EmptyState title="No chart data yet" description="Recorded activity will appear here." />
      </section>
    );
  }

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
      <h2 className="mb-4 text-base font-semibold text-slate-900">{chart.title}</h2>
      <div className="h-72 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={series.data.map((point) => ({
              label: point.label,
              [series.name]: Number(point.value),
            }))}
            margin={{ top: 8, right: 12, bottom: 8, left: 0 }}
          >
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis dataKey="label" />
            <YAxis />
            <Tooltip />
            <Bar dataKey={series.name} fill="#047857" radius={[4, 4, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </section>
  );
}
