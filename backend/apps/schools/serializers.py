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
    additional_roles = serializers.SerializerMethodField()
    role_deprecated = serializers.SerializerMethodField()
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
            "role_deprecated",
            "additional_roles",
            "is_active",
            "is_default",
            "created_at",
        ]
        read_only_fields = ["id", "school", "created_at"]

    def get_additional_roles(self, obj):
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

    def get_role_deprecated(self, obj):
        return bool(not obj.role_definition_id or not obj.role_definition.is_active)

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


class SchoolMembershipRoleUpdateSerializer(serializers.Serializer):
    role = serializers.CharField(max_length=32, required=False)
    additional_roles = serializers.ListField(
        child=serializers.CharField(max_length=32), required=False
    )

    def validate(self, attrs):
        request = self.context["request"]
        membership = self.instance
        if membership.user_id == request.user.pk:
            raise serializers.ValidationError(
                {"user": "You cannot assign or elevate your own school membership."}
            )

        primary = attrs.get("role", membership.role)
        role_definitions = {
            role.code: role
            for role in RoleDefinition.objects.filter(
                school=request.active_school,
                scope=RoleScope.SCHOOL,
                is_active=True,
                code__in={primary, *attrs.get("additional_roles", [])},
            )
        }
        primary_definition = role_definitions.get(primary)
        if primary_definition is None:
            raise serializers.ValidationError(
                {"role": "Select an active role in this school."}
            )
        additional_codes = attrs.get(
            "additional_roles",
            list(
                membership.additional_role_assignments.filter(
                    revoked_at__isnull=True,
                    role_definition__is_active=True,
                ).values_list("role_definition__code", flat=True)
            ),
        )
        if len(additional_codes) != len(set(additional_codes)):
            raise serializers.ValidationError(
                {"additional_roles": "A role may only be assigned once."}
            )
        if primary in additional_codes:
            raise serializers.ValidationError(
                {"additional_roles": "The primary role cannot also be an additional role."}
            )
        if set(additional_codes) - role_definitions.keys():
            raise serializers.ValidationError(
                {"additional_roles": "Select only active roles in this school."}
            )
        from apps.tenants.permissions import _school_permissions

        actor_permissions = _school_permissions(request)
        for role in role_definitions.values():
            if role.is_system:
                continue
            role_permissions = set(
                role.permissions.filter(is_active=True).values_list("code", flat=True)
            )
            if not role_permissions.issubset(actor_permissions):
                raise serializers.ValidationError(
                    {"roles": "You cannot assign a custom role with permissions you do not hold."}
                )
        attrs["role_definition"] = primary_definition
        attrs["additional_role_definitions"] = [
            role_definitions[code] for code in additional_codes
        ]
        return attrs
