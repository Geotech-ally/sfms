import { useQuery } from "@tanstack/react-query";

import { EmptyState, StatCard } from "../components/Layout";
import { apiFetch } from "../lib/api";
import { useAuth } from "../lib/auth";

interface LinkedStudent {
  id: string;
  admission_number: string;
  full_name: string;
  class_name: string | null;
}

interface StatementSummary {
  student_id: string;
  total_invoiced: string;
  total_paid: string;
  outstanding_balance: string;
}

function StudentBalanceCard({ student }: { student: LinkedStudent }) {
  const { data } = useQuery<StatementSummary>({
    queryKey: ["parent", "statement", student.id],
    queryFn: () => apiFetch<StatementSummary>(`/fees/statements/${student.id}/`),
  });

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
      <div className="flex items-center justify-between">
        <div>
          <h3 className="text-lg font-semibold text-slate-900">{student.full_name}</h3>
          <p className="text-xs text-slate-500">
            Adm: {student.admission_number} • {student.class_name || "Unassigned"}
          </p>
        </div>
      </div>
      {data ? (
        <div className="mt-4 grid gap-3 sm:grid-cols-3">
          <StatCard label="Billed" value={`KES ${data.total_invoiced}`} />
          <StatCard label="Paid" value={`KES ${data.total_paid}`} />
          <StatCard label="Outstanding" value={`KES ${data.outstanding_balance}`} />
        </div>
      ) : (
        <p className="mt-4 text-sm text-slate-500">Loading fee statement...</p>
      )}
    </div>
  );
}

export default function ParentPortalPage() {
  const { activeSchoolId } = useAuth();
  const { data, isLoading } = useQuery<{ results: LinkedStudent[] }>({
    queryKey: ["parent", "students", activeSchoolId],
    queryFn: () => apiFetch<{ results: LinkedStudent[] }>("/students/students/"),
    enabled: Boolean(activeSchoolId),
  });

  const students = data?.results || [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">Parent Financial Portal</h1>
        <p className="text-sm text-slate-500">
          View fee statements and verified payments for students linked to your guardian account.
        </p>
      </div>

      {isLoading ? (
        <p className="text-sm text-slate-500">Loading linked students...</p>
      ) : students.length === 0 ? (
        <EmptyState
          title="No linked students"
          description="Ask your school bursar to link your guardian account to your student's profile."
        />
      ) : (
        <div className="space-y-4">
          {students.map((student) => (
            <StudentBalanceCard key={student.id} student={student} />
          ))}
        </div>
      )}
    </div>
  );
}
