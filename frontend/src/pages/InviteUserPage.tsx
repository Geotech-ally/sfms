import { useQuery } from "@tanstack/react-query";
import { FormEvent, useState } from "react";

import { apiFetch } from "../lib/api";

interface SchoolRole {
  code: string;
  name: string;
}

export default function InviteUserPage() {
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const { data: roles, isLoading } = useQuery<{ results?: SchoolRole[] } | SchoolRole[]>({
    queryKey: ["school", "roles"],
    queryFn: () => apiFetch<{ results?: SchoolRole[] } | SchoolRole[]>("/schools/roles/"),
  });
  const availableRoles = Array.isArray(roles) ? roles : roles?.results || [];

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    setError("");
    setMessage("");
    setSubmitting(true);
    try {
      const response = await apiFetch<{ detail: string }>("/schools/invitations/", {
        method: "POST",
        body: JSON.stringify({
          email: form.get("email"),
          full_name: form.get("full_name"),
          phone_number: form.get("phone_number"),
          role: form.get("role"),
        }),
      });
      setMessage(response.detail);
      formElement.reset();
    } catch (reason) {
      setError((reason as { detail?: string }).detail || "Unable to send invitation.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-xl space-y-5">
      <header>
        <h1 className="text-2xl font-semibold text-slate-900">Invite a school user</h1>
        <p className="mt-1 text-sm text-slate-600">
          The invited user receives an account activation link. Role assignment is validated by the server.
        </p>
      </header>
      {message ? <p className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-800">{message}</p> : null}
      {error ? <p className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</p> : null}
      <form onSubmit={submit} className="space-y-4 rounded-xl border border-slate-200 bg-white p-6">
        <label className="block text-sm font-medium text-slate-700">
          Full name
          <input required name="full_name" maxLength={255} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2" />
        </label>
        <label className="block text-sm font-medium text-slate-700">
          Email
          <input required type="email" name="email" className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2" />
        </label>
        <label className="block text-sm font-medium text-slate-700">
          Phone (optional)
          <input name="phone_number" maxLength={20} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2" />
        </label>
        <label className="block text-sm font-medium text-slate-700">
          School role
          <select required name="role" disabled={isLoading || availableRoles.length === 0} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2">
            {availableRoles.map((role) => (
              <option key={role.code} value={role.code}>{role.name}</option>
            ))}
          </select>
        </label>
        <button
          type="submit"
          disabled={submitting || isLoading || availableRoles.length === 0}
          className="w-full rounded-lg bg-emerald-700 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
        >
          {submitting ? "Sending invitation..." : "Send invitation"}
        </button>
      </form>
    </div>
  );
}
