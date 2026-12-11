from decimal import Decimal
import uuid

from django.db import transaction
from django.db.models import Sum

from apps.audit.services import record_audit_event
from apps.fees.models import InvoiceStatus, StudentInvoice
from apps.payments.models import (
    Payment,
    PaymentAllocation,
    PaymentReversal,
    PaymentStatus,
    Receipt,
)


class PaymentError(Exception):
    """Raised on invalid payment allocation, duplicate reference, or reversal error."""


@transaction.atomic
def record_payment_and_receipt(
    *,
    school,
    student,
    channel: str,
    amount: Decimal,
    payment_date,
    external_reference: str,
    payer_name: str = "",
    payer_phone: str = "",
    actor=None,
    idempotency_key: str | None = None,
) -> tuple[Payment, Receipt]:
    if not isinstance(amount, Decimal) or amount <= 0:
        raise PaymentError("Payment amount must be a positive Decimal.")

    if idempotency_key:
        existing = Payment.unscoped_objects.filter(
            school=school, idempotency_key=idempotency_key
        ).first()
        if existing is not None:
            return existing, existing.receipt

    duplicate = Payment.unscoped_objects.filter(
        school=school, channel=channel, external_reference=external_reference
    ).first()
    if duplicate is not None:
        raise PaymentError(
            f"Duplicate payment reference '{external_reference}' for channel {channel}."
        )

    payment = Payment.objects.create(
        school=school,
        student=student,
        channel=channel,
        amount=amount,
        payment_date=payment_date,
        external_reference=external_reference,
        payer_name=payer_name,
        payer_phone=payer_phone,
        status=PaymentStatus.VERIFIED,
        idempotency_key=idempotency_key,
        recorded_by=actor,
    )
    receipt = Receipt.objects.create(
        school=school,
        payment=payment,
        receipt_number=f"RCT-{uuid.uuid4().hex[:10].upper()}",
    )
    record_audit_event(
        actor=actor,
        school=school,
        action="PAYMENT_RECORDED",
        resource_type="Payment",
        resource_id=str(payment.id),
        metadata={"amount": str(amount), "channel": channel, "ref": external_reference},
    )
    return payment, receipt


@transaction.atomic
def allocate_payment_to_invoice(
    *,
    school,
    payment_id,
    invoice_id,
    amount: Decimal,
    actor,
) -> PaymentAllocation:
    if not isinstance(amount, Decimal) or amount <= 0:
        raise PaymentError("Allocation amount must be a positive Decimal.")

    payment = (
        Payment.unscoped_objects.select_for_update()
        .filter(id=payment_id, school=school)
        .first()
    )
    if payment is None:
        raise PaymentError("Payment not found for active school.")
    if payment.status != PaymentStatus.VERIFIED:
        raise PaymentError("Only VERIFIED payments can be allocated.")

    invoice = (
        StudentInvoice.unscoped_objects.select_for_update()
        .filter(id=invoice_id, school=school)
        .first()
    )
    if invoice is None:
        raise PaymentError("Invoice not found for active school.")
    if invoice.status == InvoiceStatus.VOIDED:
        raise PaymentError("Cannot allocate payment to a VOIDED invoice.")

    already_allocated_payment = (
        PaymentAllocation.unscoped_objects.filter(school=school, payment=payment).aggregate(
            total=Sum("amount")
        )["total"]
        or Decimal("0.0000")
    )
    if already_allocated_payment + amount > payment.amount:
        raise PaymentError("Allocation exceeds remaining unallocated payment amount.")

    already_allocated_invoice = (
        PaymentAllocation.unscoped_objects.filter(school=school, invoice=invoice).aggregate(
            total=Sum("amount")
        )["total"]
        or Decimal("0.0000")
    )
    if already_allocated_invoice + amount > invoice.total_amount:
        raise PaymentError("Allocation exceeds invoice outstanding amount.")

    allocation = PaymentAllocation.objects.create(
        school=school,
        payment=payment,
        invoice=invoice,
        amount=amount,
        allocated_by=actor,
    )

    new_invoice_paid = already_allocated_invoice + amount
    invoice.status = (
        InvoiceStatus.PAID
        if new_invoice_paid >= invoice.total_amount
        else InvoiceStatus.PARTIALLY_PAID
    )
    invoice.save(update_fields=["status", "updated_at"])
    return allocation


@transaction.atomic
def reverse_payment(*, school, payment_id, reason: str, actor) -> PaymentReversal:
    payment = (
        Payment.unscoped_objects.select_for_update()
        .filter(id=payment_id, school=school)
        .first()
    )
    if payment is None:
        raise PaymentError("Payment not found for active school.")
    if payment.status != PaymentStatus.VERIFIED:
        raise PaymentError("Only VERIFIED payments can be reversed.")

    payment.status = PaymentStatus.REVERSED
    payment.save(update_fields=["status", "updated_at"])
    reversal = PaymentReversal.objects.create(
        school=school, payment=payment, reason=reason, reversed_by=actor
    )
    record_audit_event(
        actor=actor,
        school=school,
        action="PAYMENT_REVERSED",
        resource_type="Payment",
        resource_id=str(payment.id),
        metadata={"reason": reason},
    )
    return reversal
