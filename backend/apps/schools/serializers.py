from rest_framework import serializers

from apps.rbac.defaults import PERMISSIONS
from apps.rbac.models import (
    PermissionDefinition,
    PermissionScope,
    RoleDefinition,
    RoleScope,
)
from apps.schools.models import School, SchoolMembership


class SchoolRoleDefinitionSerializer(serializers.ModelSerializer):
    permission_codes = serializers.ListField(
        child=serializers.CharField(max_length=80), write_only=True, required=False
    )
    effective_permission_codes = serializers.SerializerMethodField()

    class Meta:
        model = RoleDefinition
        fields = [
            "id",
            "code",
            "name",
            "dashboard_key",
            "is_system",
            "effective_permission_codes",
            "permission_codes",
        ]
        read_only_fields = ["id", "is_system", "effective_permission_codes"]

    def get_effective_permission_codes(self, obj):
        return list(
            obj.permissions.filter(is_active=True)
            .values_list("code", flat=True)
            .order_by("code")
        )

    def validate(self, attrs):
        request = self.context["request"]
        codes = set(attrs.get("permission_codes", []))
        unknown = codes - set(PERMISSIONS)
        if unknown:
            raise serializers.ValidationError(
                {
                    "permission_codes": f"Unknown permissions: {', '.join(sorted(unknown))}"
                }
            )
        if any(code.startswith("platform.") for code in codes):
            raise serializers.ValidationError(
                {
                    "permission_codes": "School roles cannot contain platform permissions."
                }
            )

        from apps.tenants.permissions import _school_permissions

        grantable = _school_permissions(request) - {"roles.assign", "users.manage"}
        if not codes.issubset(grantable):
            raise serializers.ValidationError(
                {"permission_codes": "You cannot grant permissions you do not hold."}
            )
        return attrs

    def create(self, validated_data):
        codes = set(validated_data.pop("permission_codes", []))
        role = RoleDefinition.objects.create(
            school=self.context["request"].active_school,
            scope=RoleScope.SCHOOL,
            is_system=False,
            **validated_data,
        )
        role.permissions.set(
            PermissionDefinition.objects.filter(
                scope=PermissionScope.SCHOOL, code__in=codes, is_active=True
            )
        )
        return role


class SchoolSerializer(serializers.ModelSerializer):
    class Meta:
        model = School
        fields = [
            "id",
            "name",
            "code",
            "knec_code",
            "county",
            "sub_county",
            "email",
            "phone",
            "kra_pin",
            "currency",
            "status",
            "created_at",
        ]
        read_only_fields = ["id", "status", "created_at"]


class SchoolOnboardingSerializer(serializers.Serializer):
    school = SchoolSerializer()
    administrator_email = serializers.EmailField()
    administrator_full_name = serializers.CharField(max_length=255)
    administrator_phone_number = serializers.CharField(
        max_length=20, required=False, allow_blank=True
    )

    def validate_administrator_email(self, value):
        return value.strip()


class SchoolMembershipSerializer(serializers.ModelSerializer):
    user_email = serializers.EmailField(source="user.email", read_only=True)
    user_full_name = serializers.CharField(source="user.full_name", read_only=True)
    role_name = serializers.CharField(source="role_definition.name", read_only=True)
    role = serializers.CharField(max_length=32)

    class Meta:
        model = SchoolMembership
        fields = [
            "id",
            "user",
            "user_email",
            "user_full_name",
            "school",
            "role",
            "role_name",
            "is_active",
            "is_default",
            "created_at",
        ]
        read_only_fields = ["id", "school", "created_at"]

    def validate(self, attrs):
        request = self.context["request"]
        target_user = attrs.get("user")
        if target_user and target_user.pk == request.user.pk:
            raise serializers.ValidationError(
                {"user": "You cannot assign or elevate your own school membership."}
            )
        role = RoleDefinition.objects.filter(
            school=request.active_school,
            scope=RoleScope.SCHOOL,
            code=attrs.get("role"),
            is_active=True,
        ).first()
        if role is None:
            raise serializers.ValidationError(
                {"role": "Select an active role in this school."}
            )
        from apps.tenants.permissions import _school_permissions

        actor_permissions = _school_permissions(request)
        assigned_permissions = set(
            role.permissions.filter(is_active=True).values_list("code", flat=True)
        )
        if not role.is_system and not assigned_permissions.issubset(actor_permissions):
            raise serializers.ValidationError(
                {"role": "You cannot assign a role with permissions you do not hold."}
            )
        attrs["role_definition"] = role
        return attrs
