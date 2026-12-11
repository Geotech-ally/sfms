from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.accounting.views import (
    AccountingPeriodViewSet,
    AccountViewSet,
    BankAccountViewSet,
    BankReconciliationViewSet,
    BankTransactionViewSet,
    FinancialYearViewSet,
    JournalEntryViewSet,
    TrialBalanceView,
)

app_name = "accounting"

router = DefaultRouter()
router.register("accounts", AccountViewSet, basename="account")
router.register("financial-years", FinancialYearViewSet, basename="financial-year")
router.register("periods", AccountingPeriodViewSet, basename="period")
router.register("journals", JournalEntryViewSet, basename="journal")
router.register("bank-accounts", BankAccountViewSet, basename="bank-account")
router.register("bank-transactions", BankTransactionViewSet, basename="bank-transaction")
router.register("bank-reconciliations", BankReconciliationViewSet, basename="bank-reconciliation")

urlpatterns = [
    path("trial-balance/", TrialBalanceView.as_view(), name="trial-balance"),
    path("", include(router.urls)),
]
