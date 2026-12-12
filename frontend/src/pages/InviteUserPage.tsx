import { useQuery, useQueryClient } from "@tanstack/react-query";
import { FormEvent, useState } from "react";

import { apiFetch } from "../lib/api";

interface SchoolRole {
  id: string;
  code: string;
  name: string;
}

interface Membership {
  id: string;
  user_email: string;
  user_full_name: string;
  role: string;
  role_name: string | null;
  role_deprecated: boolean;
  additional_roles: Array<{ code: string; name: string }>;
  is_active: boolean;
}

export default function InviteUserPage() {
  const queryClient = useQueryClient();
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [savingMembership, setSavingMembership] = useState<string | null>(null);
  const { data: roles, isLoading } = useQuery<{ results?: SchoolRole[] } | SchoolRole[]>({
    queryKey: ["school", "roles"],
    queryFn: () => apiFetch<{ results?: SchoolRole[] } | SchoolRole[]>("/schools/roles/"),
  });
  const { data: memberships } = useQuery<{ results: Membership[] }>({
    queryKey: ["school", "memberships"],
    queryFn: () => apiFetch<{ results: Membership[] }>("/schools/memberships/"),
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

  const saveMembership = async (event: FormEvent<HTMLFormElement>, membership: Membership) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const role = String(form.get("role") || "");
    const additionalRoles = form
      .getAll("additional_roles")
      .map(String)
      .filter((code) => code !== role);
    setError("");
    setMessage("");
    setSavingMembership(membership.id);
    try {
      await apiFetch(`/schools/memberships/${membership.id}/`, {
        method: "PATCH",
        body: JSON.stringify({ role, additional_roles: additionalRoles }),
      });
      setMessage(`Roles updated for ${membership.user_email}.`);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["school", "memberships"] }),
        queryClient.invalidateQueries({ queryKey: ["auth", "me"] }),
      ]);
    } catch (reason) {
      setError((reason as { detail?: string }).detail || "Unable to update membership roles.");
    } finally {
      setSavingMembership(null);
    }
  };

  return (
    <div className="mx-auto max-w-4xl space-y-8">
      <header>
        <h1 className="text-2xl font-semibold text-slate-900">Users &amp; roles</h1>
        <p className="mt-1 text-sm text-slate-600">
          Assign active school roles to existing members or invite new users. Role grants are checked and audited by the server.
        </p>
      </header>
      {message ? <p className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-800">{message}</p> : null}
      {error ? <p className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</p> : null}
      <section className="space-y-3">
        <h2 className="text-lg font-semibold text-slate-900">Existing school memberships</h2>
        {(memberships?.results || []).map((membership) => {
          const selectedAdditional = new Set(
            membership.additional_roles.map((role) => role.code),
          );
          return (
            <form
              key={membership.id}
              onSubmit={(event) => void saveMembership(event, membership)}
              className="space-y-4 rounded-xl border border-slate-200 bg-white p-5"
            >
              <div>
                <p className="font-medium text-slate-900">{membership.user_full_name}</p>
                <p className="text-sm text-slate-500">{membership.user_email}</p>
                {membership.role_deprecated ? (
                  <p className="mt-1 text-xs text-amber-700">
                    Retired role: {membership.role}. Select an active role to restore access.
                  </p>
                ) : null}
                {!membership.is_active ? (
                  <p className="mt-1 text-xs text-slate-500">Membership is inactive.</p>
                ) : null}
              </div>
              <label className="block text-sm font-medium text-slate-700">
                Primary role
                <select
                  required
                  name="role"
                  defaultValue={membership.role_deprecated ? "" : membership.role}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
                >
                  {membership.role_deprecated ? <option value="">Select an active role</option> : null}
                  {availableRoles.map((role) => (
                    <option key={role.code} value={role.code}>{role.name}</option>
                  ))}
                </select>
              </label>
              <fieldset className="space-y-2">
                <legend className="text-sm font-medium text-slate-700">Additional responsibilities</legend>
                <div className="grid gap-2 sm:grid-cols-2">
                  {availableRoles
                    .filter((role) => role.code !== membership.role)
                    .map((role) => (
                      <label key={role.code} className="flex items-center gap-2 text-sm text-slate-700">
                        <input
                          type="checkbox"
                          name="additional_roles"
                          value={role.code}
                          defaultChecked={selectedAdditional.has(role.code)}
                        />
                        {role.name}
                      </label>
                    ))}
                </div>
              </fieldset>
              <button
                type="submit"
                disabled={savingMembership === membership.id || isLoading || !availableRoles.length}
                className="rounded-lg bg-slate-800 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
              >
                {savingMembership === membership.id ? "Saving..." : "Save roles"}
              </button>
            </form>
          );
        })}
      </section>
      <section className="space-y-3">
        <h2 className="text-lg font-semibold text-slate-900">Invite a school user</h2>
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
      </section>
    </div>
  );
}
