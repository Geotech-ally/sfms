from decimal import Decimal

from django.conf import settings
from django.db import models

from apps.academics.models import AcademicYear, SchoolClass, Term
from apps.accounting.models import Account
from apps.students.models import BoardingStatus, Student
from apps.tenants.models import TenantAwareModel


class FeeCategory(TenantAwareModel):
    name = models.CharField(max_length=120)
    code = models.CharField(max_length=32)
    income_account = models.ForeignKey(
        Account, on_delete=models.PROTECT, null=True, blank=True, related_name="fee_categories"
    )
    is_mandatory = models.BooleanField(default=True)

    class Meta:
        db_table = "fee_categories"
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(fields=["school", "code"], name="uq_fee_cat_school_code"),
        ]


class FeeStructure(TenantAwareModel):
    name = models.CharField(max_length=160)
    academic_year = models.ForeignKey(AcademicYear, on_delete=models.PROTECT)
    term = models.ForeignKey(Term, on_delete=models.PROTECT)
    school_class = models.ForeignKey(SchoolClass, on_delete=models.PROTECT)
    boarding_status = models.CharField(
        max_length=16, choices=BoardingStatus.choices, default=BoardingStatus.BOARDER
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "fee_structures"
        constraints = [
            models.UniqueConstraint(
                fields=["school", "academic_year", "term", "school_class", "boarding_status"],
                name="uq_fee_structure_scope",
            ),
        ]


class FeeStructureLine(TenantAwareModel):
    fee_structure = models.ForeignKey(
        FeeStructure, on_delete=models.CASCADE, related_name="lines"
    )
    category = models.ForeignKey(FeeCategory, on_delete=models.PROTECT)
    amount = models.DecimalField(max_digits=19, decimal_places=4)

    class Meta:
        db_table = "fee_structure_lines"
        constraints = [
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="chk_fsl_amount_pos"),
        ]


class InvoiceStatus(models.TextChoices):
    ISSUED = "ISSUED", "Issued"
    PARTIALLY_PAID = "PARTIALLY_PAID", "Partially Paid"
    PAID = "PAID", "Paid"
    VOIDED = "VOIDED", "Voided"


class StudentInvoice(TenantAwareModel):
    invoice_number = models.CharField(max_length=64, db_index=True)
    student = models.ForeignKey(Student, on_delete=models.PROTECT, related_name="invoices")
    academic_year = models.ForeignKey(AcademicYear, on_delete=models.PROTECT)
    term = models.ForeignKey(Term, on_delete=models.PROTECT)
    issue_date = models.DateField(db_index=True)
    due_date = models.DateField(null=True, blank=True)
    total_amount = models.DecimalField(max_digits=19, decimal_places=4, default=Decimal("0.0000"))
    status = models.CharField(
        max_length=20, choices=InvoiceStatus.choices, default=InvoiceStatus.ISSUED, db_index=True
    )
    notes = models.CharField(max_length=500, blank=True, default="")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)

    class Meta:
        db_table = "student_invoices"
        ordering = ["-issue_date", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["school", "invoice_number"], name="uq_invoice_school_number"
            ),
        ]


class InvoiceLine(TenantAwareModel):
    invoice = models.ForeignKey(StudentInvoice, on_delete=models.CASCADE, related_name="lines")
    category = models.ForeignKey(FeeCategory, on_delete=models.PROTECT)
    description = models.CharField(max_length=255)
    amount = models.DecimalField(max_digits=19, decimal_places=4)

    class Meta:
        db_table = "invoice_lines"
        constraints = [
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="chk_inv_line_pos"),
        ]


class AdjustmentType(models.TextChoices):
    SCHOLARSHIP = "SCHOLARSHIP", "Scholarship"
    BURSARY = "BURSARY", "Bursary"
    DISCOUNT = "DISCOUNT", "Discount"
    CREDIT_NOTE = "CREDIT_NOTE", "Credit Note"
    EXEMPTION = "EXEMPTION", "Exemption"
    OPENING_BALANCE = "OPENING_BALANCE", "Opening Balance"


class FeeAdjustment(TenantAwareModel):
    student = models.ForeignKey(Student, on_delete=models.PROTECT, related_name="fee_adjustments")
    invoice = models.ForeignKey(
        StudentInvoice, on_delete=models.PROTECT, null=True, blank=True, related_name="adjustments"
    )
    adjustment_type = models.CharField(max_length=24, choices=AdjustmentType.choices)
    amount = models.DecimalField(max_digits=19, decimal_places=4)
    is_credit = models.BooleanField(default=True)
    reference = models.CharField(max_length=64)
    description = models.CharField(max_length=255)
    effective_date = models.DateField()
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)

    class Meta:
        db_table = "fee_adjustments"
        ordering = ["-effective_date"]
        constraints = [
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="chk_fee_adj_pos"),
        ]
