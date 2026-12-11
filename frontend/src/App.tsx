import { Navigate, Route, Routes } from "react-router-dom";

import { AppShell } from "./components/Layout";
import { getAccessToken } from "./lib/api";
import { AuthProvider } from "./lib/auth";
import AccountingPage from "./pages/AccountingPage";
import BudgetsPage from "./pages/BudgetsPage";
import ExpensesPage from "./pages/ExpensesPage";
import FeesPage from "./pages/FeesPage";
import FinanceDashboardPage from "./pages/FinanceDashboardPage";
import LoginPage from "./pages/LoginPage";
import ParentPortalPage from "./pages/ParentPortalPage";
import PaymentsPage from "./pages/PaymentsPage";
import PlatformAdminPage from "./pages/PlatformAdminPage";
import ReportsPage from "./pages/ReportsPage";
import StudentsPage from "./pages/StudentsPage";

function ProtectedRoutes() {
  if (!getAccessToken()) {
    return <Navigate to="/login" replace />;
  }
  return (
    <AppShell>
      <Routes>
        <Route path="/finance" element={<FinanceDashboardPage />} />
        <Route path="/finance/fees" element={<FeesPage />} />
        <Route path="/finance/payments" element={<PaymentsPage />} />
        <Route path="/finance/accounting" element={<AccountingPage />} />
        <Route path="/finance/expenses" element={<ExpensesPage />} />
        <Route path="/finance/budgets" element={<BudgetsPage />} />
        <Route path="/finance/reports" element={<ReportsPage />} />
        <Route path="/school/students" element={<StudentsPage />} />
        <Route path="/parent" element={<ParentPortalPage />} />
        <Route path="/platform" element={<PlatformAdminPage />} />
        <Route path="*" element={<Navigate to="/finance" replace />} />
      </Routes>
    </AppShell>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/*" element={<ProtectedRoutes />} />
      </Routes>
    </AuthProvider>
  );
}
