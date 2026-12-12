from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from apps.tenants.models import UUIDModel


class PermissionScope(models.TextChoices):
    SCHOOL = "SCHOOL", "School"
    PLATFORM = "PLATFORM", "Platform"


class PermissionDefinition(UUIDModel):
    code = models.CharField(max_length=80, unique=True)
    description = models.CharField(max_length=255)
    scope = models.CharField(max_length=16, choices=PermissionScope.choices)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "rbac_permissions"
        ordering = ["code"]

    def __str__(self):
        return self.code


class RoleScope(models.TextChoices):
    SCHOOL = "SCHOOL", "School"
    PLATFORM = "PLATFORM", "Platform"


class RoleDefinition(UUIDModel):
    school = models.ForeignKey(
        "schools.School",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="role_definitions",
    )
    scope = models.CharField(max_length=16, choices=RoleScope.choices)
    code = models.CharField(max_length=32)
    name = models.CharField(max_length=120)
    dashboard_key = models.CharField(max_length=32, blank=True, default="")
    is_system = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    permissions = models.ManyToManyField(
        PermissionDefinition, blank=True, related_name="roles"
    )

    class Meta:
        db_table = "rbac_roles"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["school", "code"],
                condition=models.Q(scope=RoleScope.SCHOOL),
                name="uq_rbac_school_role",
            ),
            models.UniqueConstraint(
                fields=["code"],
                condition=models.Q(scope=RoleScope.PLATFORM),
                name="uq_rbac_platform_role",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(scope=RoleScope.SCHOOL, school__isnull=False)
                    | models.Q(scope=RoleScope.PLATFORM, school__isnull=True)
                ),
                name="chk_rbac_role_scope",
            ),
        ]

    def __str__(self):
        return f"{self.name} ({self.code})"

    def save(self, *args, **kwargs):
        if self.scope == RoleScope.SCHOOL and not self.school_id:
            raise ValidationError("School roles must belong to a school.")
        if self.scope == RoleScope.PLATFORM and self.school_id:
            raise ValidationError("Platform roles cannot belong to a school.")
        super().save(*args, **kwargs)


class PlatformRoleAssignment(UUIDModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="platform_role_assignments",
    )
    role = models.ForeignKey(
        RoleDefinition,
        on_delete=models.PROTECT,
        related_name="platform_assignments",
    )

    class Meta:
        db_table = "rbac_platform_assignments"
        constraints = [
            models.UniqueConstraint(
                fields=["user", "role"], name="uq_rbac_platform_assignment"
            ),
        ]

    def clean(self):
        if self.role_id and self.role.scope != RoleScope.PLATFORM:
            raise ValidationError("Only platform-scoped roles can be assigned here.")

    def save(self, *args, **kwargs):
        if self.role_id and (
            self.role.scope != RoleScope.PLATFORM or self.role.school_id is not None
        ):
            raise ValidationError("Only platform-scoped roles can be assigned here.")
        super().save(*args, **kwargs)


def get_school_role_codes(membership):
    roles = []
    primary = getattr(membership, "role_definition", None)
    if (
        primary is not None
        and primary.is_active
        and primary.scope == RoleScope.SCHOOL
        and primary.school_id == membership.school_id
    ):
        roles.append(primary)
    assignments = getattr(membership, "additional_role_assignments", None)
    if assignments is not None:
        roles.extend(
            assignment.role_definition
            for assignment in assignments.select_related("role_definition").filter(
                revoked_at__isnull=True,
                role_definition__is_active=True,
                role_definition__scope=RoleScope.SCHOOL,
                role_definition__school_id=membership.school_id,
            )
        )
    return frozenset(role.code for role in roles)


def get_school_permission_codes(membership):
    role_codes = get_school_role_codes(membership)
    if not role_codes:
        return frozenset()
    role_ids = []
    primary = getattr(membership, "role_definition", None)
    if primary is not None and primary.code in role_codes:
        role_ids.append(primary.pk)
    assignments = getattr(membership, "additional_role_assignments", None)
    if assignments is not None:
        role_ids.extend(
            assignments.filter(
                revoked_at__isnull=True,
                role_definition__is_active=True,
                role_definition__scope=RoleScope.SCHOOL,
                role_definition__school_id=membership.school_id,
                role_definition__code__in=role_codes,
            ).values_list("role_definition_id", flat=True)
        )
    return frozenset(
        PermissionDefinition.objects.filter(
            roles__id__in=role_ids,
            is_active=True,
            scope=PermissionScope.SCHOOL,
        ).values_list("code", flat=True)
    )


def get_platform_permission_codes(user):
    return frozenset(
        PermissionDefinition.objects.filter(
            roles__platform_assignments__user=user,
            roles__scope=RoleScope.PLATFORM,
            roles__school__isnull=True,
            roles__is_active=True,
            is_active=True,
            scope=PermissionScope.PLATFORM,
        ).values_list("code", flat=True)
    )
