from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.suppliers.views import SupplierInvoiceViewSet, SupplierViewSet

app_name = "suppliers"

router = DefaultRouter()
router.register("vendors", SupplierViewSet, basename="supplier")
router.register("invoices", SupplierInvoiceViewSet, basename="supplier-invoice")

urlpatterns = [path("", include(router.urls))]
