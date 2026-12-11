from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.budgets.views import BudgetLineViewSet, BudgetViewSet

app_name = "budgets"

router = DefaultRouter()
router.register("plans", BudgetViewSet, basename="budget")
router.register("lines", BudgetLineViewSet, basename="budget-line")

urlpatterns = [path("", include(router.urls))]
