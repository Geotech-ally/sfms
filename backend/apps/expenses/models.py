from django.conf import settings
from django.db import models

from apps.academics.models import Department
from apps.accounting.models import Account, BankAccount
from apps.suppliers.models import Supplier
from apps.tenants.models import TenantAwareModel


class ExpenseCategory(TenantAwareModel):
    name = models.CharField(max_length=120)
    code = models.CharField(max_length=32)
    expense_account = models.ForeignKey(
        Account, on_delete=models.PROTECT, null=True, blank=True, related_name="expense_categories"
    )

    class Meta:
        db_table = "expense_categories"
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(fields=["school", "code"], name="uq_exp_cat_school_code"),
        ]


class ExpenseStatus(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    SUBMITTED = "SUBMITTED", "Submitted"
    APPROVED = "APPROVED", "Approved"
    REJECTED = "REJECTED", "Rejected"
    PAID = "PAID", "Paid"
    REVERSED = "REVERSED", "Reversed"


class ExpenseRequest(TenantAwareModel):
    reference = models.CharField(max_length=64)
    category = models.ForeignKey(ExpenseCategory, on_delete=models.PROTECT)
    department = models.ForeignKey(
        Department, on_delete=models.PROTECT, null=True, blank=True
    )
    supplier = models.ForeignKey(
        Supplier, on_delete=models.PROTECT, null=True, blank=True
    )
    description = models.CharField(max_length=500)
    amount = models.DecimalField(max_digits=19, decimal_places=4)
    expense_date = models.DateField(db_index=True)
    status = models.CharField(
        max_length=16, choices=ExpenseStatus.choices, default=ExpenseStatus.SUBMITTED, db_index=True
    )
    initiated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="initiated_expenses"
    )
    supporting_document_url = models.CharField(max_length=500, blank=True, default="")

    class Meta:
        db_table = "expense_requests"
        ordering = ["-expense_date", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["school", "reference"], name="uq_expense_school_ref"
            ),
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="chk_expense_pos"),
        ]


class ExpensePayment(TenantAwareModel):
    expense = models.ForeignKey(
        ExpenseRequest, on_delete=models.PROTECT, related_name="payments"
    )
    bank_account = models.ForeignKey(
        BankAccount, on_delete=models.PROTECT, null=True, blank=True
    )
    payment_date = models.DateField()
    amount = models.DecimalField(max_digits=19, decimal_places=4)
    reference = models.CharField(max_length=128)
    paid_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)

    class Meta:
        db_table = "expense_payments"
        constraints = [
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="chk_exp_pay_pos"),
        ]
