from django.conf import settings
from django.db import models

from apps.schools.models import SchoolRole
from apps.tenants.models import TenantAwareModel


class ApprovalRule(TenantAwareModel):
    resource_type = models.CharField(max_length=64)  # e.g., "ExpenseRequest", "Budget"
    min_amount = models.DecimalField(max_digits=19, decimal_places=4)
    max_amount = models.DecimalField(max_digits=19, decimal_places=4, null=True, blank=True)
    required_role = models.CharField(max_length=32, choices=SchoolRole.choices)
    require_maker_checker = models.BooleanField(default=True)

    class Meta:
        db_table = "approval_rules"
        ordering = ["min_amount"]


class ApprovalDecision(models.TextChoices):
    APPROVED = "APPROVED", "Approved"
    REJECTED = "REJECTED", "Rejected"


class ApprovalRecord(TenantAwareModel):
    resource_type = models.CharField(max_length=64, db_index=True)
    resource_id = models.UUIDField(db_index=True)
    initiator = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="initiated_approvals"
    )
    approver = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="decided_approvals"
    )
    decision = models.CharField(max_length=16, choices=ApprovalDecision.choices)
    comment = models.CharField(max_length=500, blank=True, default="")

    class Meta:
        db_table = "approval_records"
        ordering = ["-created_at"]
