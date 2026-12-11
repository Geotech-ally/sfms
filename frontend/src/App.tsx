import { Navigate, Route, Routes } from "react-router-dom";

import { AppShell } from "./components/Layout";
import { getAccessToken } from "./lib/api";
import { AuthProvider, useAuth } from "./lib/auth";
import AccountingPage from "./pages/AccountingPage";
import {
  AccountActivationPage,
  ChangePasswordPage,
  ForgotPasswordPage,
  ResetPasswordPage,
} from "./pages/AuthenticationPages";
import BudgetsPage from "./pages/BudgetsPage";
import ExpensesPage from "./pages/ExpensesPage";
import FeesPage from "./pages/FeesPage";
import InviteUserPage from "./pages/InviteUserPage";
import LoginPage from "./pages/LoginPage";
import ParentPortalPage from "./pages/ParentPortalPage";
import PaymentsPage from "./pages/PaymentsPage";
import PlatformAdminPage from "./pages/PlatformAdminPage";
import ReportsPage from "./pages/ReportsPage";
import RoleDashboardPage from "./pages/RoleDashboardPage";
import StudentsPage from "./pages/StudentsPage";

function RequirePermission({
  permission,
  children,
}: {
  permission: string;
  children: React.ReactNode;
}) {
  const { hasPermission } = useAuth();
  if (!hasPermission(permission)) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-8">
        <h1 className="text-lg font-semibold text-slate-900">Access denied</h1>
        <p className="mt-1 text-sm text-slate-600">Your active school role does not grant this permission.</p>
      </div>
    );
  }
  return children;
}

function ProtectedRoutes() {
  const { isLoading, sessionState, user, activeMembership, platformPermissions } = useAuth();
  if (isLoading) return <p className="p-8 text-sm text-slate-500">Loading your account...</p>;
  if (sessionState === "error") {
    return (
      <div className="m-8 rounded-xl border border-red-200 bg-red-50 p-6 text-sm text-red-800" role="alert">
        Authentication service is temporarily unavailable. Please try again.
      </div>
    );
  }
  if (!getAccessToken()) return <Navigate to="/login" replace />;
  if (!user) return <Navigate to="/login" replace />;
  const dashboardPath = activeMembership
    ? `/dashboard/${activeMembership.dashboard_key}`
    : platformPermissions.includes("platform.usage.view")
      ? "/platform"
      : "/unauthorized";
  return (
    <AppShell>
      <Routes>
        <Route path="/unauthorized" element={<div className="rounded-xl bg-white p-8"><h1 className="font-semibold">Access denied</h1><p className="mt-1 text-sm text-slate-600">Your account is not authorized for a school or platform area.</p></div>} />
        <Route path="/finance" element={<Navigate to={dashboardPath} replace />} />
        <Route path="/dashboard/principal" element={<RoleDashboardPage dashboardKey="principal" />} />
        <Route path="/dashboard/deputy" element={<RoleDashboardPage dashboardKey="deputy" />} />
        <Route path="/dashboard/bursar" element={<RoleDashboardPage dashboardKey="bursar" />} />
        <Route path="/dashboard/accountant" element={<RoleDashboardPage dashboardKey="accountant" />} />
        <Route path="/dashboard/cashier" element={<RoleDashboardPage dashboardKey="cashier" />} />
        <Route path="/dashboard/teacher" element={<RoleDashboardPage dashboardKey="teacher" />} />
        <Route path="/dashboard/parent" element={<RoleDashboardPage dashboardKey="parent" />} />
        <Route path="/dashboard/school_admin" element={<RoleDashboardPage dashboardKey="school_admin" />} />
        <Route path="/dashboard/auditor" element={<RoleDashboardPage dashboardKey="auditor" />} />
        <Route path="/finance/fees" element={<RequirePermission permission="fees.view"><FeesPage /></RequirePermission>} />
        <Route path="/finance/payments" element={<RequirePermission permission="payments.view"><PaymentsPage /></RequirePermission>} />
        <Route path="/finance/accounting" element={<RequirePermission permission="accounting.view"><AccountingPage /></RequirePermission>} />
        <Route path="/finance/expenses" element={<RequirePermission permission="expenses.view"><ExpensesPage /></RequirePermission>} />
        <Route path="/finance/budgets" element={<RequirePermission permission="budgets.view"><BudgetsPage /></RequirePermission>} />
        <Route path="/finance/reports" element={<RequirePermission permission="reports.financial.view"><ReportsPage /></RequirePermission>} />
        <Route path="/settings/password" element={<ChangePasswordPage />} />
        <Route path="/school/students" element={<RequirePermission permission="students.view"><StudentsPage /></RequirePermission>} />
        <Route path="/school/users/invite" element={<RequirePermission permission="roles.assign"><InviteUserPage /></RequirePermission>} />
        <Route path="/parent" element={<RequirePermission permission="dashboard.parent.view"><ParentPortalPage /></RequirePermission>} />
        <Route path="/platform" element={user.platform_permissions.includes("platform.usage.view") || user.platform_permissions.includes("platform.subscriptions.manage") ? <PlatformAdminPage /> : <Navigate to="/unauthorized" replace />} />
        <Route path="/unauthorized" element={<div className="rounded-xl bg-white p-8"><h1 className="font-semibold">Access denied</h1><p className="mt-1 text-sm text-slate-600">Your account is not authorized for this area.</p></div>} />
        <Route path="*" element={<Navigate to={dashboardPath} replace />} />
      </Routes>
    </AppShell>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/forgot-password" element={<ForgotPasswordPage />} />
        <Route path="/reset-password" element={<ResetPasswordPage />} />
        <Route path="/activate" element={<AccountActivationPage />} />
        <Route path="/*" element={<ProtectedRoutes />} />
      </Routes>
    </AuthProvider>
  );
}
