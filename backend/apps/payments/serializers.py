from rest_framework import serializers

from apps.payments.models import Payment, PaymentAllocation, Receipt


class ReceiptSerializer(serializers.ModelSerializer):
    class Meta:
        model = Receipt
        fields = ["id", "receipt_number", "issued_at"]


class PaymentAllocationSerializer(serializers.ModelSerializer):
    class Meta:
        model = PaymentAllocation
        fields = ["id", "payment", "invoice", "amount", "created_at"]
        read_only_fields = fields


class PaymentSerializer(serializers.ModelSerializer):
    receipt = ReceiptSerializer(read_only=True)
    allocations = PaymentAllocationSerializer(many=True, read_only=True)

    class Meta:
        model = Payment
        fields = [
            "id",
            "student",
            "channel",
            "amount",
            "payment_date",
            "external_reference",
            "payer_name",
            "payer_phone",
            "status",
            "receipt",
            "allocations",
            "created_at",
        ]
        read_only_fields = fields
