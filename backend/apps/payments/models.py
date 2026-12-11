from django.conf import settings
from django.db import models

from apps.students.models import Student
from apps.tenants.models import TenantAwareModel


class PaymentChannel(models.TextChoices):
    MPESA = "MPESA", "M-Pesa"
    BANK_TRANSFER = "BANK_TRANSFER", "Bank Transfer"
    BANK_DEPOSIT = "BANK_DEPOSIT", "Bank Deposit"
    CASH = "CASH", "Cash"
    CHEQUE = "CHEQUE", "Cheque"


class PaymentStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    VERIFIED = "VERIFIED", "Verified"
    REVERSED = "REVERSED", "Reversed"
    FAILED = "FAILED", "Failed"


class Payment(TenantAwareModel):
    student = models.ForeignKey(
        Student, on_delete=models.PROTECT, null=True, blank=True, related_name="payments"
    )
    channel = models.CharField(max_length=24, choices=PaymentChannel.choices, db_index=True)
    amount = models.DecimalField(max_digits=19, decimal_places=4)
    payment_date = models.DateTimeField(db_index=True)
    external_reference = models.CharField(max_length=128, db_index=True)
    payer_name = models.CharField(max_length=255, blank=True, default="")
    payer_phone = models.CharField(max_length=32, blank=True, default="")
    status = models.CharField(
        max_length=16, choices=PaymentStatus.choices, default=PaymentStatus.VERIFIED, db_index=True
    )
    idempotency_key = models.CharField(max_length=128, null=True, blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True
    )

    class Meta:
        db_table = "payments"
        ordering = ["-payment_date"]
        constraints = [
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="chk_payment_pos"),
            models.UniqueConstraint(
                fields=["school", "channel", "external_reference"],
                name="uq_payment_school_channel_ref",
            ),
            models.UniqueConstraint(
                fields=["school", "idempotency_key"],
                condition=models.Q(idempotency_key__isnull=False),
                name="uq_payment_school_idempotency",
            ),
        ]


class PaymentAllocation(TenantAwareModel):
    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, related_name="allocations")
    invoice = models.ForeignKey(
        "fees.StudentInvoice", on_delete=models.PROTECT, related_name="payment_allocations"
    )
    amount = models.DecimalField(max_digits=19, decimal_places=4)
    allocated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)

    class Meta:
        db_table = "payment_allocations"
        constraints = [
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="chk_alloc_pos"),
        ]


class PaymentReversal(TenantAwareModel):
    payment = models.OneToOneField(Payment, on_delete=models.PROTECT, related_name="reversal")
    reason = models.CharField(max_length=500)
    reversed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)

    class Meta:
        db_table = "payment_reversals"


class Receipt(TenantAwareModel):
    payment = models.OneToOneField(Payment, on_delete=models.PROTECT, related_name="receipt")
    receipt_number = models.CharField(max_length=64)
    issued_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "receipts"
        constraints = [
            models.UniqueConstraint(
                fields=["school", "receipt_number"], name="uq_receipt_school_num"
            ),
        ]
