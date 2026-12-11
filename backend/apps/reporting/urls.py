from django.urls import path

from apps.reporting.views import (
    BalanceSheetView,
    BudgetPerformanceReportView,
    CashFlowStatementView,
    ExpenditureReportView,
    FeeCollectionReportView,
    GeneralLedgerView,
    IncomeStatementView,
    PlatformDashboardView,
    SchoolDashboardKPIView,
    TrialBalanceExportView,
)

app_name = "reporting"

urlpatterns = [
    path("dashboard/", SchoolDashboardKPIView.as_view(), name="school-dashboard"),
    path("dashboard/<str:dashboard_key>/", SchoolDashboardKPIView.as_view(), name="role-dashboard"),
    path("platform-dashboard/", PlatformDashboardView.as_view(), name="platform-dashboard"),
    path("general-ledger/", GeneralLedgerView.as_view(), name="general-ledger"),
    path("income-statement/", IncomeStatementView.as_view(), name="income-statement"),
    path("balance-sheet/", BalanceSheetView.as_view(), name="balance-sheet"),
    path("cash-flow/", CashFlowStatementView.as_view(), name="cash-flow"),
    path("fee-collections/", FeeCollectionReportView.as_view(), name="fee-collections"),
    path("expenditure/", ExpenditureReportView.as_view(), name="expenditure-report"),
    path("budget-performance/", BudgetPerformanceReportView.as_view(), name="budget-performance"),
    path("trial-balance/export/", TrialBalanceExportView.as_view(), name="trial-balance-export"),
]
