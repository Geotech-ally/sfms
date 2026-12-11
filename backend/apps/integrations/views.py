from decimal import Decimal
import hmac
import os

from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.integrations.daraja import DarajaClient, DarajaError
from apps.integrations.models import MpesaSTKStatus, MpesaSTKTransaction
from apps.payments.models import PaymentChannel
from apps.payments.services import record_payment_and_receipt
from apps.students.models import Student
from apps.tenants.permissions import HasActiveSchoolMembership


class InitiateSTKPushView(APIView):
    permission_classes = [HasActiveSchoolMembership]

    def post(self, request):
        data = request.data
        try:
            student = Student.objects.get(id=data["student_id"])
            amount = Decimal(str(data["amount"]))
            phone = str(data["phone_number"]).strip()
            callback_url = os.environ.get("DARAJA_CALLBACK_URL", "")
            if not callback_url:
                raise DarajaError("DARAJA_CALLBACK_URL is not configured.")

            client = DarajaClient()
            daraja_resp = client.initiate_stk_push(
                phone_number=phone,
                amount=amount,
                account_reference=student.admission_number,
                callback_url=callback_url,
            )
            stk_tx = MpesaSTKTransaction.objects.create(
                school=request.active_school,
                student=student,
                phone_number=phone,
                amount=amount,
                account_reference=student.admission_number,
                merchant_request_id=daraja_resp.get("MerchantRequestID", ""),
                checkout_request_id=daraja_resp["CheckoutRequestID"],
            )
        except (KeyError, ValueError, Student.DoesNotExist, DarajaError) as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            {"checkout_request_id": stk_tx.checkout_request_id, "status": stk_tx.status},
            status=status.HTTP_201_CREATED,
        )


class DarajaCallbackView(APIView):
    """Server-side, idempotent Safaricom Daraja STK callback handler."""

    permission_classes = [AllowAny]

    @transaction.atomic
    def post(self, request):
        expected_secret = os.environ.get("DARAJA_CALLBACK_SECRET", "")
        provided_secret = request.query_params.get("token", "")
        if expected_secret and not hmac.compare_digest(expected_secret, provided_secret):
            return Response({"detail": "Invalid callback token."}, status=status.HTTP_403_FORBIDDEN)

        stk_callback = request.data.get("Body", {}).get("stkCallback", {})
        checkout_id = stk_callback.get("CheckoutRequestID")
        if not checkout_id:
            return Response({"detail": "Missing CheckoutRequestID."}, status=status.HTTP_400_BAD_REQUEST)

        stk_tx = (
            MpesaSTKTransaction.unscoped_objects.select_for_update()
            .select_related("school", "student")
            .filter(checkout_request_id=checkout_id)
            .first()
        )
        if stk_tx is None:
            return Response({"ResultCode": 0, "ResultDesc": "Accepted"})

        # Idempotent: already processed
        if stk_tx.status != MpesaSTKStatus.INITIATED:
            return Response({"ResultCode": 0, "ResultDesc": "Already processed"})

        result_code = int(stk_callback.get("ResultCode", -1))
        stk_tx.result_code = result_code
        stk_tx.result_desc = str(stk_callback.get("ResultDesc", ""))[:255]
        stk_tx.raw_callback = request.data

        if result_code == 0:
            items = stk_callback.get("CallbackMetadata", {}).get("Item", [])
            meta = {item.get("Name"): item.get("Value") for item in items}
            receipt_no = str(meta.get("MpesaReceiptNumber", checkout_id))
            amount = Decimal(str(meta.get("Amount", stk_tx.amount)))

            payment, _ = record_payment_and_receipt(
                school=stk_tx.school,
                student=stk_tx.student,
                channel=PaymentChannel.MPESA,
                amount=amount,
                payment_date=timezone.now(),
                external_reference=receipt_no,
                payer_phone=str(meta.get("PhoneNumber", stk_tx.phone_number)),
                idempotency_key=f"mpesa:{checkout_id}",
            )
            stk_tx.mpesa_receipt_number = receipt_no
            stk_tx.payment = payment
            stk_tx.status = MpesaSTKStatus.SUCCESS
        else:
            stk_tx.status = MpesaSTKStatus.FAILED

        stk_tx.save()
        return Response({"ResultCode": 0, "ResultDesc": "Accepted"})
