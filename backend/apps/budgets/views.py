from decimal import Decimal

from django.db.models import Sum
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.approvals.services import ApprovalError, process_approval_decision
from apps.budgets.models import Budget, BudgetLine, BudgetStatus
from apps.expenses.models import ExpenseRequest, ExpenseStatus
from apps.schools.models import SchoolRole
from apps.tenants.permissions import has_school_permission

BUDGET_ROLES = (
    SchoolRole.SCHOOL_ADMIN,
    SchoolRole.PRINCIPAL,
    SchoolRole.BURSAR,
    SchoolRole.ACCOUNTANT,
)


class BudgetLineSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)

    class Meta:
        model = BudgetLine
        fields = ["id", "budget", "category", "category_name", "planned_amount"]
        read_only_fields = ["id"]


class BudgetSerializer(serializers.ModelSerializer):
    lines = BudgetLineSerializer(many=True, read_only=True)

    class Meta:
        model = Budget
        fields = [
            "id",
            "name",
            "academic_year",
            "term",
            "department",
            "status",
            "lines",
            "created_at",
        ]
        read_only_fields = ["id", "status", "created_at"]


class BudgetViewSet(viewsets.ModelViewSet):
    serializer_class = BudgetSerializer

    def get_permissions(self):
        if self.action in ["list", "retrieve", "utilization"]:
            return [has_school_permission("budgets.view")()]
        if self.action == "approve":
            return [has_school_permission("expenses.approve")()]
        return [has_school_permission("budgets.manage")()]

    def get_queryset(self):
        return Budget.objects.prefetch_related("lines__category").all()

    def perform_create(self, serializer):
        serializer.save(school=self.request.active_school, created_by=self.request.user)

    @action(
        detail=True,
        methods=["post"],
        permission_classes=[has_school_permission("expenses.approve")],
    )
    def approve(self, request, pk=None):
        budget = self.get_object()
        if budget.status == BudgetStatus.APPROVED:
            return Response({"detail": "Budget is already approved."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            process_approval_decision(
                school=request.active_school,
                resource_type="Budget",
                resource_id=budget.id,
                initiator=budget.created_by,
                approver=request.user,
                decision="APPROVED",
                comment=request.data.get("comment", ""),
                require_maker_checker=True,
            )
        except ApprovalError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_403_FORBIDDEN)
        budget.status = BudgetStatus.APPROVED
        budget.approved_by = request.user
        budget.save(update_fields=["status", "approved_by", "updated_at"])
        return Response(BudgetSerializer(budget).data)

    @action(detail=True, methods=["get"])
    def utilization(self, request, pk=None):
        budget = self.get_object()
        rows = []
        for line in budget.lines.select_related("category").all():
            actual = (
                ExpenseRequest.objects.filter(
                    category=line.category,
                    status__in=[ExpenseStatus.APPROVED, ExpenseStatus.PAID],
                ).aggregate(total=Sum("amount"))["total"]
                or Decimal("0.0000")
            )
            rows.append(
                {
                    "category_id": str(line.category_id),
                    "category_name": line.category.name,
                    "planned_amount": str(line.planned_amount),
                    "actual_amount": str(actual),
                    "variance": str(line.planned_amount - actual),
                }
            )
        return Response({"budget_id": str(budget.id), "lines": rows})


class BudgetLineViewSet(viewsets.ModelViewSet):
    serializer_class = BudgetLineSerializer

    def get_permissions(self):
        required = (
            "budgets.view"
            if self.action in ["list", "retrieve"]
            else "budgets.manage"
        )
        return [has_school_permission(required)()]

    def get_queryset(self):
        return BudgetLine.objects.all()

    def perform_create(self, serializer):
        budget = serializer.validated_data["budget"]
        if budget.status == BudgetStatus.APPROVED:
            raise serializers.ValidationError("Approved budgets cannot be modified directly; use a revision.")
        serializer.save(school=self.request.active_school)
