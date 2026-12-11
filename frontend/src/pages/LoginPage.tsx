import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ApiError, apiFetch, setAccessToken, setActiveSchoolId } from "../lib/api";
import { useAuth } from "../lib/auth";

export default function LoginPage() {
  const navigate = useNavigate();
  const { user, activeMembership, platformPermissions } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!user || submitting) return;
    if (activeMembership) {
      navigate(`/dashboard/${activeMembership.dashboard_key}`, { replace: true });
    } else if (platformPermissions.length > 0) {
      navigate("/platform", { replace: true });
    }
  }, [user, activeMembership, platformPermissions, submitting, navigate]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const data = await apiFetch<{ access: string }>("/auth/login/", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      setAccessToken(data.access);
      const profile = await apiFetch<{
        memberships: Array<{ school_id: string; dashboard_key: string; is_default: boolean }>;
        platform_permissions: string[];
      }>("/accounts/me/");
      const membership =
        profile.memberships.find((item) => item.is_default) || profile.memberships[0];
      if (membership) {
        await apiFetch("/accounts/select-school/", {
          method: "POST",
          body: JSON.stringify({ school_id: membership.school_id }),
        });
        setActiveSchoolId(membership.school_id);
        navigate(`/dashboard/${membership.dashboard_key}`, { replace: true });
      } else if (profile.platform_permissions.length > 0) {
        navigate("/platform", { replace: true });
      } else {
        throw new Error("Your account has no active school membership or platform access.");
      }
    } catch (err) {
      const apiError = err as ApiError;
      setAccessToken(null);
      setError(
        apiError.code === "account_disabled"
          ? "This account is disabled. Contact your school administrator."
          : apiError.detail || "Invalid email or password.",
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4">
      <div className="w-full max-w-md rounded-xl border border-slate-200 bg-white p-8 shadow-sm">
        <p className="text-xs font-semibold uppercase tracking-wider text-emerald-700">
          SFMS Kenya
        </p>
        <h1 className="mt-1 text-2xl font-semibold text-slate-900">Sign in to your account</h1>

        {error ? (
          <div className="mt-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
            {error}
          </div>
        ) : null}

        <form onSubmit={handleSubmit} className="mt-6 space-y-4">
          <div>
            <label className="block text-sm font-medium text-slate-700">Email address</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-slate-700">Password</label>
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-lg bg-emerald-700 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-800 disabled:opacity-50"
          >
            {submitting ? "Signing in..." : "Sign in"}
          </button>
        </form>
        <p className="mt-4 text-center text-sm">
          <a className="font-medium text-emerald-700 hover:underline" href="/forgot-password">
            Forgot your password?
          </a>
        </p>
      </div>
    </div>
  );
}
