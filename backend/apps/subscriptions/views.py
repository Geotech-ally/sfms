from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.audit.services import record_audit_event
from apps.schools.models import SchoolStatus
from apps.subscriptions.models import (
    SchoolSubscription,
    SubscriptionPlan,
    SubscriptionStatus,
)
from apps.tenants.permissions import has_platform_permission


class SubscriptionPlanSerializer(serializers.ModelSerializer):
    class Meta:
        model = SubscriptionPlan
        fields = [
            "id",
            "name",
            "code",
            "monthly_price_kes",
            "annual_price_kes",
            "max_students",
            "is_active",
        ]
        read_only_fields = ["id"]


class SchoolSubscriptionSerializer(serializers.ModelSerializer):
    school_name = serializers.CharField(source="school.name", read_only=True)
    plan_name = serializers.CharField(source="plan.name", read_only=True)

    class Meta:
        model = SchoolSubscription
        fields = [
            "id",
            "school",
            "school_name",
            "plan",
            "plan_name",
            "billing_cycle",
            "status",
            "current_period_start",
            "current_period_end",
        ]
        read_only_fields = ["id"]


class SubscriptionPlanViewSet(viewsets.ModelViewSet):
    serializer_class = SubscriptionPlanSerializer
    permission_classes = [has_platform_permission("platform.subscriptions.manage")]
    queryset = SubscriptionPlan.objects.all()


class SchoolSubscriptionViewSet(viewsets.ModelViewSet):
    serializer_class = SchoolSubscriptionSerializer
    permission_classes = [has_platform_permission("platform.subscriptions.manage")]
    queryset = SchoolSubscription.objects.select_related("school", "plan").all()

    @action(detail=True, methods=["post"])
    def suspend(self, request, pk=None):
        sub = self.get_object()
        sub.status = SubscriptionStatus.SUSPENDED
        sub.save(update_fields=["status", "updated_at"])
        sub.school.status = SchoolStatus.SUSPENDED
        sub.school.save(update_fields=["status", "updated_at"])
        record_audit_event(
            actor=request.user,
            school=sub.school,
            action="SUBSCRIPTION_SUSPENDED",
            resource_type="SchoolSubscription",
            resource_id=str(sub.id),
            request=request,
        )
        return Response({"status": sub.status})

    @action(detail=True, methods=["post"])
    def reactivate(self, request, pk=None):
        sub = self.get_object()
        sub.status = SubscriptionStatus.ACTIVE
        sub.save(update_fields=["status", "updated_at"])
        sub.school.status = SchoolStatus.ACTIVE
        sub.school.save(update_fields=["status", "updated_at"])
        record_audit_event(
            actor=request.user,
            school=sub.school,
            action="SUBSCRIPTION_REACTIVATED",
            resource_type="SchoolSubscription",
            resource_id=str(sub.id),
            request=request,
        )
        return Response({"status": sub.status})
