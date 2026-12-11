from rest_framework import serializers

from apps.fees.models import (
    FeeAdjustment,
    FeeCategory,
    FeeStructure,
    FeeStructureLine,
    InvoiceLine,
    StudentInvoice,
)


class FeeCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = FeeCategory
        fields = ["id", "name", "code", "income_account", "is_mandatory"]
        read_only_fields = ["id"]


class FeeStructureLineSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)

    class Meta:
        model = FeeStructureLine
        fields = ["id", "fee_structure", "category", "category_name", "amount"]
        read_only_fields = ["id"]


class FeeStructureSerializer(serializers.ModelSerializer):
    lines = FeeStructureLineSerializer(many=True, read_only=True)

    class Meta:
        model = FeeStructure
        fields = [
            "id",
            "name",
            "academic_year",
            "term",
            "school_class",
            "boarding_status",
            "is_active",
            "lines",
        ]
        read_only_fields = ["id"]


class InvoiceLineSerializer(serializers.ModelSerializer):
    class Meta:
        model = InvoiceLine
        fields = ["id", "category", "description", "amount"]
        read_only_fields = ["id"]


class StudentInvoiceSerializer(serializers.ModelSerializer):
    lines = InvoiceLineSerializer(many=True, read_only=True)
    student_admission_number = serializers.CharField(source="student.admission_number", read_only=True)

    class Meta:
        model = StudentInvoice
        fields = [
            "id",
            "invoice_number",
            "student",
            "student_admission_number",
            "academic_year",
            "term",
            "issue_date",
            "due_date",
            "total_amount",
            "status",
            "notes",
            "lines",
        ]
        read_only_fields = ["id", "invoice_number", "total_amount", "status"]


class FeeAdjustmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = FeeAdjustment
        fields = [
            "id",
            "student",
            "invoice",
            "adjustment_type",
            "amount",
            "is_credit",
            "reference",
            "description",
            "effective_date",
        ]
        read_only_fields = ["id"]
