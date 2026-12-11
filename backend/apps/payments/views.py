from datetime import datetime
from decimal import Decimal

from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.payments.models import Payment
from apps.payments.serializers import PaymentAllocationSerializer, PaymentSerializer
from apps.payments.services import (
    PaymentError,
    allocate_payment_to_invoice,
    record_payment_and_receipt,
    reverse_payment,
)
from apps.schools.models import SchoolRole
from apps.students.models import Student
from apps.tenants.permissions import has_school_permission


class PaymentViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = PaymentSerializer

    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [has_school_permission("payments.view")()]
        required = {
            "record": "payments.record",
            "allocate": "payments.allocate",
            "reverse": "payments.reverse",
        }.get(self.action, "payments.view")
        return [has_school_permission(required)()]

    def get_queryset(self):
        qs = Payment.objects.select_related("student", "receipt").prefetch_related("allocations").all()
        if self.request.active_membership.role == SchoolRole.PARENT:
            qs = qs.filter(student__guardian_links__guardian__user=self.request.user).distinct()
        return qs

    @action(detail=False, methods=["post"], url_path="record")
    def record(self, request):
        data = request.data
        try:
            student = (
                Student.objects.get(id=data["student_id"]) if data.get("student_id") else None
            )
            pay_dt = (
                datetime.fromisoformat(data["payment_date"])
                if data.get("payment_date")
                else timezone.now()
            )
            payment, _ = record_payment_and_receipt(
                school=request.active_school,
                student=student,
                channel=data["channel"],
                amount=Decimal(str(data["amount"])),
                payment_date=pay_dt,
                external_reference=data["external_reference"],
                payer_name=data.get("payer_name", ""),
                payer_phone=data.get("payer_phone", ""),
                actor=request.user,
                idempotency_key=data.get("idempotency_key"),
            )
        except (KeyError, ValueError, Student.DoesNotExist, PaymentError) as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(PaymentSerializer(payment).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def allocate(self, request, pk=None):
        data = request.data
        try:
            allocation = allocate_payment_to_invoice(
                school=request.active_school,
                payment_id=pk,
                invoice_id=data["invoice_id"],
                amount=Decimal(str(data["amount"])),
                actor=request.user,
            )
        except (KeyError, ValueError, PaymentError) as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(PaymentAllocationSerializer(allocation).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def reverse(self, request, pk=None):
        try:
            reverse_payment(
                school=request.active_school,
                payment_id=pk,
                reason=request.data.get("reason", "Manual reversal"),
                actor=request.user,
            )
        except PaymentError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"status": "REVERSED"})
