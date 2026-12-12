from rest_framework import serializers

from apps.accounts.models import User, UserSession
from apps.accounts.security import user_mfa_enabled, user_requires_mfa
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
    additional_roles = serializers.SerializerMethodField()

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
            "additional_roles",
            "permissions",
            "is_default",
        ]

    def get_permissions(self, obj: SchoolMembership):
        return sorted(get_school_permission_codes(obj))

    def get_additional_roles(self, obj: SchoolMembership):
        return [
            {
                "code": assignment.role_definition.code,
                "name": assignment.role_definition.name,
            }
            for assignment in obj.additional_role_assignments.select_related(
                "role_definition"
            ).filter(
                revoked_at__isnull=True,
                role_definition__is_active=True,
            )
        ]


class MeSerializer(serializers.ModelSerializer):
    memberships = serializers.SerializerMethodField()
    platform_permissions = serializers.SerializerMethodField()
    is_platform_admin = serializers.SerializerMethodField()
    mfa_enabled = serializers.SerializerMethodField()
    mfa_required = serializers.SerializerMethodField()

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
            "mfa_enabled",
            "mfa_required",
        ]

    def get_mfa_enabled(self, obj: User):
        return user_mfa_enabled(obj)

    def get_mfa_required(self, obj: User):
        return user_requires_mfa(obj)

    def get_memberships(self, obj: User):
        qs = obj.school_memberships.select_related("school", "role_definition").filter(
            is_active=True,
            school__status__in=["ACTIVE", "ONBOARDING"],
        )
        return UserMembershipSummarySerializer(qs, many=True).data

    def get_platform_permissions(self, obj: User):
        return sorted(get_platform_permission_codes(obj))

    def get_is_platform_admin(self, obj: User):
        return bool(get_platform_permission_codes(obj))


class UserSessionSerializer(serializers.ModelSerializer):
    is_current = serializers.SerializerMethodField()

    class Meta:
        model = UserSession
        fields = (
            "id",
            "created_at",
            "last_seen_at",
            "expires_at",
            "ip_address",
            "user_agent",
            "is_current",
        )

    def get_is_current(self, obj: UserSession):
        request = self.context.get("request")
        auth = getattr(request, "auth", None) or {}
        sid = auth.get("sid") if hasattr(auth, "get") else None
        return bool(sid) and str(sid) == str(obj.id)
