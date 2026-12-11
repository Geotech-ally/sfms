from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.fees.views import (
    FeeAdjustmentViewSet,
    FeeCategoryViewSet,
    FeeStructureLineViewSet,
    FeeStructureViewSet,
    StudentFeeStatementView,
    StudentInvoiceViewSet,
)

app_name = "fees"

router = DefaultRouter()
router.register("categories", FeeCategoryViewSet, basename="fee-category")
router.register("structures", FeeStructureViewSet, basename="fee-structure")
router.register("structure-lines", FeeStructureLineViewSet, basename="fee-structure-line")
router.register("invoices", StudentInvoiceViewSet, basename="student-invoice")
router.register("adjustments", FeeAdjustmentViewSet, basename="fee-adjustment")

urlpatterns = [
    path("statements/<uuid:student_id>/", StudentFeeStatementView.as_view(), name="student-statement"),
    path("", include(router.urls)),
]
