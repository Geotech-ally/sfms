import { FormEvent, useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import { ApiError, apiFetch, setAccessToken } from "../lib/api";

function AuthForm({
  title,
  description,
  submitLabel,
  onSubmit,
  fields,
  message,
}: {
  title: string;
  description: string;
  submitLabel: string;
  onSubmit: (event: FormEvent<HTMLFormElement>) => Promise<string | void>;
  fields: Array<{ name: string; label: string; type: string; autoComplete?: string }>;
  message?: React.ReactNode;
}) {
  const [values, setValues] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      const result = await onSubmit(event);
      if (typeof result === "string") setSuccess(result);
    } catch (reason) {
      const apiError = reason as ApiError;
      setError(apiError.detail || "Unable to complete this request.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4">
      <div className="w-full max-w-md rounded-xl border border-slate-200 bg-white p-8 shadow-sm">
        <p className="text-xs font-semibold uppercase tracking-wider text-emerald-700">SFMS Kenya</p>
        <h1 className="mt-1 text-2xl font-semibold text-slate-900">{title}</h1>
        <p className="mt-2 text-sm text-slate-600">{description}</p>
        {message}
        {error ? (
          <div className="mt-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
            {error}
          </div>
        ) : null}
        {success ? (
          <div className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800" role="status">
            {success}
          </div>
        ) : null}
        <form onSubmit={handleSubmit} className="mt-6 space-y-4">
          {fields.map((field) => (
            <div key={field.name}>
              <label className="block text-sm font-medium text-slate-700" htmlFor={field.name}>
                {field.label}
              </label>
              <input
                id={field.name}
                name={field.name}
                type={field.type}
                required
                autoComplete={field.autoComplete}
                value={values[field.name] || ""}
                onChange={(event) =>
                  setValues((current) => ({ ...current, [field.name]: event.target.value }))
                }
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          ))}
          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-lg bg-emerald-700 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-800 disabled:opacity-50"
          >
            {submitting ? "Please wait..." : submitLabel}
          </button>
        </form>
        <p className="mt-5 text-center text-sm text-slate-600">
          <Link className="font-medium text-emerald-700 hover:underline" to="/login">
            Back to sign in
          </Link>
        </p>
      </div>
    </div>
  );
}

export function ForgotPasswordPage() {
  return (
    <AuthForm
      title="Forgot password"
      description="Enter your account email. If an active account matches, we will send reset instructions."
      submitLabel="Send reset instructions"
      fields={[{ name: "email", label: "Email address", type: "email", autoComplete: "email" }]}
      onSubmit={async (event) => {
        const email = new FormData(event.currentTarget).get("email");
        await apiFetch("/auth/password-reset/", {
          method: "POST",
          body: JSON.stringify({ email }),
        });
        return "If an active account matches that email, reset instructions have been sent.";
      }}
      message={null}
    />
  );
}

function PasswordActionPage({ activation = false }: { activation?: boolean }) {
  const [search] = useSearchParams();
  const navigate = useNavigate();
  const hashSearch = new URLSearchParams(window.location.hash.slice(1));
  const uid = hashSearch.get("uid") || search.get("uid") || "";
  const token = hashSearch.get("token") || search.get("token") || "";
  useEffect(() => {
    if (window.location.hash) {
      window.history.replaceState(null, "", window.location.pathname + window.location.search);
    }
  }, []);
  return (
    <AuthForm
      title={activation ? "Activate your account" : "Reset your password"}
      description={
        activation
          ? "Choose a secure password to activate your invited account."
          : "Choose a new password. The link can only be used once."
      }
      submitLabel={activation ? "Activate account" : "Reset password"}
      fields={[
        {
          name: "password",
          label: "New password",
          type: "password",
          autoComplete: "new-password",
        },
      ]}
      onSubmit={async (event) => {
        const password = new FormData(event.currentTarget).get("password");
        await apiFetch(activation ? "/auth/activate/" : "/auth/password-reset/confirm/", {
          method: "POST",
          body: JSON.stringify({ uid, token, password }),
        });
        navigate("/login", { replace: true });
      }}
      message={null}
    />
  );
}

export function ResetPasswordPage() {
  return <PasswordActionPage />;
}

export function AccountActivationPage() {
  return <PasswordActionPage activation />;
}

export function ChangePasswordPage() {
  return (
    <AuthForm
      title="Change password"
      description="Confirm your current password and choose a new password."
      submitLabel="Change password"
      fields={[
        {
          name: "current_password",
          label: "Current password",
          type: "password",
          autoComplete: "current-password",
        },
        {
          name: "new_password",
          label: "New password",
          type: "password",
          autoComplete: "new-password",
        },
      ]}
      onSubmit={async (event) => {
        const form = new FormData(event.currentTarget);
        await apiFetch("/auth/password-change/", {
          method: "POST",
          body: JSON.stringify({
            current_password: form.get("current_password"),
            new_password: form.get("new_password"),
          }),
        });
        setAccessToken(null);
        window.location.href = "/login";
      }}
      message={null}
    />
  );
}
