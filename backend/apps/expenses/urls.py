from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.expenses.views import (
    ExpenseCategoryViewSet,
    ExpensePaymentViewSet,
    ExpenseRequestViewSet,
)

app_name = "expenses"

router = DefaultRouter()
router.register("categories", ExpenseCategoryViewSet, basename="expense-category")
router.register("requests", ExpenseRequestViewSet, basename="expense-request")
router.register("payments", ExpensePaymentViewSet, basename="expense-payment")

urlpatterns = [path("", include(router.urls))]
