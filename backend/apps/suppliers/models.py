from decimal import Decimal

from django.db import models

from apps.tenants.models import TenantAwareModel


class Supplier(TenantAwareModel):
    name = models.CharField(max_length=255)
    kra_pin = models.CharField(max_length=32, blank=True, default="")
    phone = models.CharField(max_length=32, blank=True, default="")
    email = models.EmailField(max_length=255, blank=True, default="")
    address = models.CharField(max_length=255, blank=True, default="")
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "suppliers"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["school", "name"], name="uq_supplier_school_name"),
        ]


class SupplierInvoiceStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    APPROVED = "APPROVED", "Approved"
    PARTIALLY_PAID = "PARTIALLY_PAID", "Partially Paid"
    PAID = "PAID", "Paid"


class SupplierInvoice(TenantAwareModel):
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name="invoices")
    invoice_number = models.CharField(max_length=64)
    invoice_date = models.DateField()
    due_date = models.DateField(null=True, blank=True)
    total_amount = models.DecimalField(max_digits=19, decimal_places=4)
    amount_paid = models.DecimalField(max_digits=19, decimal_places=4, default=Decimal("0.0000"))
    status = models.CharField(
        max_length=20, choices=SupplierInvoiceStatus.choices, default=SupplierInvoiceStatus.PENDING
    )

    class Meta:
        db_table = "supplier_invoices"
        ordering = ["-invoice_date"]
        constraints = [
            models.UniqueConstraint(
                fields=["school", "supplier", "invoice_number"],
                name="uq_supplier_invoice_num",
            ),
            models.CheckConstraint(condition=models.Q(total_amount__gt=0), name="chk_sup_inv_pos"),
        ]
