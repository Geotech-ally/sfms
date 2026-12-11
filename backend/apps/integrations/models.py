from django.db import models

from apps.payments.models import Payment
from apps.students.models import Student
from apps.tenants.models import TenantAwareModel


class MpesaSTKStatus(models.TextChoices):
    INITIATED = "INITIATED", "Initiated"
    SUCCESS = "SUCCESS", "Success"
    FAILED = "FAILED", "Failed"


class MpesaSTKTransaction(TenantAwareModel):
    student = models.ForeignKey(
        Student, on_delete=models.PROTECT, null=True, blank=True, related_name="mpesa_requests"
    )
    phone_number = models.CharField(max_length=20)
    amount = models.DecimalField(max_digits=19, decimal_places=4)
    account_reference = models.CharField(max_length=64)
    merchant_request_id = models.CharField(max_length=128, blank=True, default="")
    checkout_request_id = models.CharField(max_length=128, unique=True, db_index=True)
    mpesa_receipt_number = models.CharField(max_length=64, blank=True, default="", db_index=True)
    result_code = models.IntegerField(null=True, blank=True)
    result_desc = models.CharField(max_length=255, blank=True, default="")
    status = models.CharField(
        max_length=16, choices=MpesaSTKStatus.choices, default=MpesaSTKStatus.INITIATED
    )
    payment = models.OneToOneField(
        Payment, on_delete=models.PROTECT, null=True, blank=True, related_name="mpesa_stk"
    )
    raw_callback = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "mpesa_stk_transactions"
        ordering = ["-created_at"]
