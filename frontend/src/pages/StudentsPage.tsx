import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { EmptyState } from "../components/Layout";
import { apiFetch } from "../lib/api";
import { useAuth } from "../lib/auth";

interface StudentRow {
  id: string;
  admission_number: string;
  full_name: string;
  boarding_status: string;
  class_name: string | null;
  status: string;
}

export default function StudentsPage() {
  const { activeSchoolId } = useAuth();
  const [search, setSearch] = useState("");

  const { data, isLoading } = useQuery<{ results: StudentRow[] }>({
    queryKey: ["students", activeSchoolId, search],
    queryFn: () =>
      apiFetch<{ results: StudentRow[] }>(
        `/students/students/${search ? `?search=${encodeURIComponent(search)}` : ""}`
      ),
    enabled: Boolean(activeSchoolId),
  });

  const students = data?.results || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">Students & Fee Accounts</h1>
          <p className="text-sm text-slate-500">Tenant-isolated student directory.</p>
        </div>
        <input
          type="search"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search admission no. or name..."
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
        />
      </div>

      {isLoading ? (
        <p className="text-sm text-slate-500">Loading students...</p>
      ) : students.length === 0 ? (
        <EmptyState
          title="No students registered"
          description="Add students individually or via CSV bulk import to begin billing."
        />
      ) : (
        <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Adm No.</th>
                <th className="px-4 py-3">Full Name</th>
                <th className="px-4 py-3">Class</th>
                <th className="px-4 py-3">Boarding</th>
                <th className="px-4 py-3">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {students.map((s) => (
                <tr key={s.id}>
                  <td className="px-4 py-3 font-medium text-slate-900">{s.admission_number}</td>
                  <td className="px-4 py-3 text-slate-700">{s.full_name}</td>
                  <td className="px-4 py-3 text-slate-600">{s.class_name || "Unassigned"}</td>
                  <td className="px-4 py-3 text-slate-600">{s.boarding_status}</td>
                  <td className="px-4 py-3 text-slate-600">{s.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
