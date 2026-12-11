from decimal import Decimal

from django.conf import settings
from django.db import models

from apps.academics.models import AcademicYear, Department, Term
from apps.expenses.models import ExpenseCategory
from apps.tenants.models import TenantAwareModel


class BudgetStatus(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    APPROVED = "APPROVED", "Approved"


class Budget(TenantAwareModel):
    name = models.CharField(max_length=160)
    academic_year = models.ForeignKey(AcademicYear, on_delete=models.PROTECT)
    term = models.ForeignKey(Term, on_delete=models.PROTECT, null=True, blank=True)
    department = models.ForeignKey(
        Department, on_delete=models.PROTECT, null=True, blank=True
    )
    status = models.CharField(
        max_length=16, choices=BudgetStatus.choices, default=BudgetStatus.DRAFT, db_index=True
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_budgets"
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="approved_budgets",
    )

    class Meta:
        db_table = "budgets"
        ordering = ["-created_at"]


class BudgetLine(TenantAwareModel):
    budget = models.ForeignKey(Budget, on_delete=models.CASCADE, related_name="lines")
    category = models.ForeignKey(ExpenseCategory, on_delete=models.PROTECT)
    planned_amount = models.DecimalField(max_digits=19, decimal_places=4)

    class Meta:
        db_table = "budget_lines"
        constraints = [
            models.UniqueConstraint(
                fields=["school", "budget", "category"], name="uq_budget_line_cat"
            ),
            models.CheckConstraint(
                condition=models.Q(planned_amount__gte=0), name="chk_budget_line_nonneg"
            ),
        ]


class BudgetRevision(TenantAwareModel):
    budget = models.ForeignKey(Budget, on_delete=models.PROTECT, related_name="revisions")
    category = models.ForeignKey(ExpenseCategory, on_delete=models.PROTECT)
    previous_amount = models.DecimalField(max_digits=19, decimal_places=4, default=Decimal("0.0000"))
    new_amount = models.DecimalField(max_digits=19, decimal_places=4)
    reason = models.CharField(max_length=500)
    revised_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)

    class Meta:
        db_table = "budget_revisions"
        ordering = ["-created_at"]
