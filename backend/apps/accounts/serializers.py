from rest_framework import serializers

from apps.accounts.models import User
from apps.rbac.models import get_platform_permission_codes, get_school_permission_codes
from apps.schools.models import SchoolMembership


class UserMembershipSummarySerializer(serializers.ModelSerializer):
    school_id = serializers.UUIDField(source="school.id", read_only=True)
    school_name = serializers.CharField(source="school.name", read_only=True)
    school_code = serializers.CharField(source="school.code", read_only=True)
    school_status = serializers.CharField(source="school.status", read_only=True)
    role_name = serializers.CharField(source="role_definition.name", read_only=True)
    dashboard_key = serializers.CharField(
        source="role_definition.dashboard_key", read_only=True
    )
    permissions = serializers.SerializerMethodField()

    class Meta:
        model = SchoolMembership
        fields = [
            "id",
            "school_id",
            "school_name",
            "school_code",
            "school_status",
            "role",
            "role_name",
            "dashboard_key",
            "permissions",
            "is_default",
        ]

    def get_permissions(self, obj: SchoolMembership):
        return sorted(get_school_permission_codes(obj))


class MeSerializer(serializers.ModelSerializer):
    memberships = serializers.SerializerMethodField()
    platform_permissions = serializers.SerializerMethodField()
    is_platform_admin = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "full_name",
            "phone_number",
            "is_platform_admin",
            "platform_permissions",
            "memberships",
        ]

    def get_memberships(self, obj: User):
        qs = obj.school_memberships.select_related("school", "role_definition").filter(
            is_active=True,
            role_definition__is_active=True,
            school__status__in=["ACTIVE", "ONBOARDING"],
        )
        return UserMembershipSummarySerializer(qs, many=True).data

    def get_platform_permissions(self, obj: User):
        return sorted(get_platform_permission_codes(obj))

    def get_is_platform_admin(self, obj: User):
        return bool(get_platform_permission_codes(obj))
