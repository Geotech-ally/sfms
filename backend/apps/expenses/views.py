from django.db import transaction
from django.db.models import Q
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.approvals.models import ApprovalDecision, ApprovalRule
from apps.approvals.services import ApprovalError, process_approval_decision
from apps.expenses.models import ExpenseCategory, ExpensePayment, ExpenseRequest, ExpenseStatus
from apps.rbac.models import get_school_role_codes
from apps.tenants.permissions import has_school_permission


class ExpenseCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = ExpenseCategory
        fields = ["id", "name", "code", "expense_account"]
        read_only_fields = ["id"]


class ExpenseRequestSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    initiated_by_name = serializers.CharField(source="initiated_by.full_name", read_only=True)

    class Meta:
        model = ExpenseRequest
        fields = [
            "id",
            "reference",
            "category",
            "category_name",
            "department",
            "supplier",
            "description",
            "amount",
            "expense_date",
            "status",
            "initiated_by",
            "initiated_by_name",
            "supporting_document_url",
            "created_at",
        ]
        read_only_fields = ["id", "status", "initiated_by", "created_at"]


class ExpensePaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = ExpensePayment
        fields = ["id", "expense", "bank_account", "payment_date", "amount", "reference"]
        read_only_fields = ["id"]


class ExpenseCategoryViewSet(viewsets.ModelViewSet):
    serializer_class = ExpenseCategorySerializer
    permission_classes = [has_school_permission("expenses.create")]

    def get_queryset(self):
        return ExpenseCategory.objects.all()

    def perform_create(self, serializer):
        serializer.save(school=self.request.active_school)


class ExpenseRequestViewSet(viewsets.ModelViewSet):
    serializer_class = ExpenseRequestSerializer

    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [has_school_permission("expenses.view")()]
        if self.action == "decide":
            return [has_school_permission("expenses.approve")()]
        if self.action == "create":
            return [has_school_permission("expenses.create")()]
        return [has_school_permission("expenses.create")()]

    def get_queryset(self):
        return ExpenseRequest.objects.select_related("category", "initiated_by").all()

    def perform_create(self, serializer):
        serializer.save(school=self.request.active_school, initiated_by=self.request.user)

    @action(
        detail=True,
        methods=["post"],
        permission_classes=[has_school_permission("expenses.approve")],
    )
    @transaction.atomic
    def decide(self, request, pk=None):
        expense = self.get_object()
        if expense.status != ExpenseStatus.SUBMITTED:
            return Response(
                {"detail": "Only SUBMITTED expenses can be approved or rejected."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        matching_rule = ApprovalRule.objects.filter(
            school=request.active_school,
            resource_type="ExpenseRequest",
            required_role__in=get_school_role_codes(request.active_membership),
            min_amount__lte=expense.amount,
        ).filter(Q(max_amount__isnull=True) | Q(max_amount__gte=expense.amount))
        if not matching_rule.exists():
            return Response(
                {"detail": "No approval rule authorizes your role for this expense amount."},
                status=status.HTTP_403_FORBIDDEN,
            )
        decision = request.data.get("decision")
        comment = request.data.get("comment", "")
        try:
            process_approval_decision(
                school=request.active_school,
                resource_type="ExpenseRequest",
                resource_id=expense.id,
                initiator=expense.initiated_by,
                approver=request.user,
                decision=decision,
                comment=comment,
                require_maker_checker=True,
            )
        except ApprovalError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_403_FORBIDDEN)

        expense.status = (
            ExpenseStatus.APPROVED
            if decision == ApprovalDecision.APPROVED
            else ExpenseStatus.REJECTED
        )
        expense.save(update_fields=["status", "updated_at"])
        return Response(ExpenseRequestSerializer(expense).data)


class ExpensePaymentViewSet(viewsets.ModelViewSet):
    serializer_class = ExpensePaymentSerializer

    def get_permissions(self):
        required = (
            "expenses.view"
            if self.action in ["list", "retrieve"]
            else "expenses.approve"
        )
        return [has_school_permission(required)()]

    def get_queryset(self):
        return ExpensePayment.objects.all()

    def perform_create(self, serializer):
        payment = serializer.save(school=self.request.active_school, paid_by=self.request.user)
        expense = payment.expense
        expense.status = ExpenseStatus.PAID
        expense.save(update_fields=["status", "updated_at"])
