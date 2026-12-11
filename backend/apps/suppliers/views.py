from rest_framework import serializers, viewsets

from apps.schools.models import SchoolRole
from apps.suppliers.models import Supplier, SupplierInvoice
from apps.tenants.permissions import has_school_role

SUPPLIER_ROLES = (
    SchoolRole.SCHOOL_ADMIN,
    SchoolRole.PRINCIPAL,
    SchoolRole.BURSAR,
    SchoolRole.ACCOUNTANT,
)


class SupplierSerializer(serializers.ModelSerializer):
    class Meta:
        model = Supplier
        fields = ["id", "name", "kra_pin", "phone", "email", "address", "is_active"]
        read_only_fields = ["id"]


class SupplierInvoiceSerializer(serializers.ModelSerializer):
    supplier_name = serializers.CharField(source="supplier.name", read_only=True)

    class Meta:
        model = SupplierInvoice
        fields = [
            "id",
            "supplier",
            "supplier_name",
            "invoice_number",
            "invoice_date",
            "due_date",
            "total_amount",
            "amount_paid",
            "status",
        ]
        read_only_fields = ["id", "amount_paid", "status"]


class SupplierViewSet(viewsets.ModelViewSet):
    serializer_class = SupplierSerializer
    permission_classes = [has_school_role(*SUPPLIER_ROLES)]

    def get_queryset(self):
        return Supplier.objects.all()

    def perform_create(self, serializer):
        serializer.save(school=self.request.active_school)


class SupplierInvoiceViewSet(viewsets.ModelViewSet):
    serializer_class = SupplierInvoiceSerializer
    permission_classes = [has_school_role(*SUPPLIER_ROLES)]

    def get_queryset(self):
        return SupplierInvoice.objects.select_related("supplier").all()

    def perform_create(self, serializer):
        serializer.save(school=self.request.active_school)
