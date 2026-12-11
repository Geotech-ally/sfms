from datetime import date
from decimal import Decimal
import uuid

from django.db import transaction
from django.db.models import Sum

from apps.fees.models import (
    FeeAdjustment,
    FeeStructure,
    InvoiceLine,
    InvoiceStatus,
    StudentInvoice,
)
from apps.payments.models import Payment, PaymentAllocation, PaymentStatus


def calculate_student_balance(*, school, student) -> dict:
    """Authoritative server-side student fee balance calculation using Decimal."""
    invoiced = (
        StudentInvoice.unscoped_objects.filter(school=school, student=student)
        .exclude(status=InvoiceStatus.VOIDED)
        .aggregate(total=Sum("total_amount"))["total"]
        or Decimal("0.0000")
    )

    credit_adj = (
        FeeAdjustment.unscoped_objects.filter(school=school, student=student, is_credit=True)
        .aggregate(total=Sum("amount"))["total"]
        or Decimal("0.0000")
    )
    debit_adj = (
        FeeAdjustment.unscoped_objects.filter(school=school, student=student, is_credit=False)
        .aggregate(total=Sum("amount"))["total"]
        or Decimal("0.0000")
    )

    total_paid = (
        Payment.unscoped_objects.filter(
            school=school, student=student, status=PaymentStatus.VERIFIED
        ).aggregate(total=Sum("amount"))["total"]
        or Decimal("0.0000")
    )
    allocated = (
        PaymentAllocation.unscoped_objects.filter(
            school=school,
            payment__student=student,
            payment__status=PaymentStatus.VERIFIED,
        ).aggregate(total=Sum("amount"))["total"]
        or Decimal("0.0000")
    )

    net_billed = invoiced + debit_adj - credit_adj
    outstanding = net_billed - total_paid
    return {
        "student_id": str(student.id),
        "total_invoiced": str(invoiced),
        "debit_adjustments": str(debit_adj),
        "credit_adjustments": str(credit_adj),
        "total_paid": str(total_paid),
        "allocated_payments": str(allocated),
        "unallocated_advance": str(total_paid - allocated),
        "outstanding_balance": str(outstanding),
    }


@transaction.atomic
def generate_invoice_from_structure(
    *,
    school,
    student,
    fee_structure: FeeStructure,
    issue_date: date,
    actor,
    due_date: date | None = None,
) -> StudentInvoice:
    lines = list(fee_structure.lines.select_related("category").all())
    if not lines:
        raise ValueError("Cannot generate invoice from an empty fee structure.")

    total = sum((line.amount for line in lines), Decimal("0.0000"))
    invoice_number = f"INV-{fee_structure.academic_year.name}-T{fee_structure.term.term_number}-{uuid.uuid4().hex[:8].upper()}"

    invoice = StudentInvoice.objects.create(
        school=school,
        invoice_number=invoice_number,
        student=student,
        academic_year=fee_structure.academic_year,
        term=fee_structure.term,
        issue_date=issue_date,
        due_date=due_date,
        total_amount=total,
        status=InvoiceStatus.ISSUED,
        created_by=actor,
    )
    InvoiceLine.objects.bulk_create(
        [
            InvoiceLine(
                school=school,
                invoice=invoice,
                category=line.category,
                description=line.category.name,
                amount=line.amount,
            )
            for line in lines
        ]
    )
    return invoice
