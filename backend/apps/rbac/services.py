from django.db import transaction

from apps.rbac.defaults import PERMISSIONS, PLATFORM_ROLE_DEFAULTS, SCHOOL_ROLE_DEFAULTS
from apps.rbac.models import (
    PermissionDefinition,
    PermissionScope,
    PlatformRoleAssignment,
    RoleDefinition,
    RoleScope,
)


@transaction.atomic
def ensure_rbac_definitions():
    permission_rows = [
        PermissionDefinition.objects.get_or_create(
            code=code,
            defaults={
                "description": description,
                "scope": PermissionScope.PLATFORM if code.startswith("platform.") else PermissionScope.SCHOOL,
            },
        )[0]
        for code, description in PERMISSIONS.items()
    ]
    permissions = {permission.code: permission for permission in permission_rows}

    for role_code, role_data in PLATFORM_ROLE_DEFAULTS.items():
        role, _ = RoleDefinition.objects.get_or_create(
            scope=RoleScope.PLATFORM,
            school=None,
            code=role_code,
            defaults={"name": role_data["name"], "is_system": True},
        )
        role.permissions.set(permissions[code] for code in role_data["permissions"])


@transaction.atomic
def ensure_school_roles(school):
    ensure_rbac_definitions()
    RoleDefinition.objects.filter(
        school=school,
        scope=RoleScope.SCHOOL,
        is_system=True,
        code__in={"DEPUTY_PRINCIPAL", "TEACHER", "PARENT", "CASHIER", "ACCOUNTS_CLERK"},
    ).update(is_active=False)
    permissions = {p.code: p for p in PermissionDefinition.objects.filter(is_active=True)}
    for role_code, role_data in SCHOOL_ROLE_DEFAULTS.items():
        role, _ = RoleDefinition.objects.get_or_create(
            school=school,
            scope=RoleScope.SCHOOL,
            code=role_code,
            defaults={
                "name": role_data["name"],
                "dashboard_key": role_data["dashboard_key"],
                "is_system": True,
                "is_active": True,
            },
        )
        if not role.is_active:
            role.is_active = True
            role.save(update_fields=["is_active", "updated_at"])
        role.permissions.set(permissions[code] for code in role_data["permissions"])


def assign_default_school_role(membership):
    if membership.role_definition_id:
        return
    role = RoleDefinition.objects.filter(
        school_id=membership.school_id,
        scope=RoleScope.SCHOOL,
        code=membership.role,
        is_active=True,
    ).first()
    if role:
        type(membership).objects.filter(pk=membership.pk).update(role_definition=role)


def assign_platform_admin_role(user):
    if not user.is_platform_admin:
        return
    role = RoleDefinition.objects.filter(
        school__isnull=True,
        scope=RoleScope.PLATFORM,
        code="PLATFORM_ADMIN",
        is_active=True,
    ).first()
    if role:
        PlatformRoleAssignment.objects.get_or_create(user=user, role=role)
