from uuid import UUID

from django.db import connection
from rest_framework.permissions import BasePermission


def _active_membership(request):
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated:
        return None

    membership = getattr(request, "active_membership", None)
    if (
        membership is not None
        and membership.user_id == user.pk
        and membership.is_active
        and membership.school.status in ["ACTIVE", "ONBOARDING"]
    ):
        return membership

    school_id_raw = request.META.get("HTTP_X_SCHOOL_ID")
    if not school_id_raw:
        return None
    try:
        school_id = UUID(str(school_id_raw))
    except (TypeError, ValueError):
        return None

    from apps.schools.models import SchoolMembership
    from apps.tenants.context import set_current_school_id

    membership = (
        SchoolMembership.objects.select_related("school", "role_definition")
        .filter(
            user=user,
            school_id=school_id,
            is_active=True,
            school__status__in=["ACTIVE", "ONBOARDING"],
            role_definition__is_active=True,
            role_definition__school_id=school_id,
        )
        .first()
    )
    if membership is None:
        return None

    request.active_school = membership.school
    request.active_membership = membership
    set_current_school_id(membership.school_id)
    if connection.vendor == "postgresql":
        with connection.cursor() as cursor:
            cursor.execute("SET LOCAL app.current_school_id = %s", [str(school_id)])
    return membership


def _school_permissions(request) -> frozenset[str]:
    membership = _active_membership(request)
    if membership is None:
        return frozenset()
    cached = getattr(request, "_rbac_school_permissions", None)
    if cached is None:
        from apps.rbac.models import get_school_permission_codes

        cached = get_school_permission_codes(membership)
        request._rbac_school_permissions = cached
        request.rbac_permissions = cached
    return cached


def _platform_permissions(request) -> frozenset[str]:
    if not request.user or not request.user.is_authenticated:
        return frozenset()
    cached = getattr(request, "_rbac_platform_permissions", None)
    if cached is None:
        from apps.rbac.models import get_platform_permission_codes

        cached = get_platform_permission_codes(request.user)
        request._rbac_platform_permissions = cached
    return cached


class IsPlatformAdmin(BasePermission):
    """Compatibility permission requiring the database-backed school-management grant."""

    def has_permission(self, request, view) -> bool:
        return bool(
            request.user
            and request.user.is_authenticated
            and "platform.schools.manage" in _platform_permissions(request)
        )


def has_platform_permission(permission_code: str):
    class _PlatformPermission(BasePermission):
        message = f"Requires platform permission '{permission_code}'."

        def has_permission(self, request, view) -> bool:
            return bool(
                request.user
                and request.user.is_authenticated
                and permission_code in _platform_permissions(request)
            )

    return _PlatformPermission


class HasActiveSchoolMembership(BasePermission):
    """Requires an authenticated user with a verified active SchoolMembership bound to the request."""

    message = "An active school context (verified via X-School-ID membership) is required."

    def has_permission(self, request, view) -> bool:
        membership = _active_membership(request)
        return bool(
            request.user
            and request.user.is_authenticated
            and membership is not None
        )


def has_school_permission(permission_code: str):
    class _SchoolPermission(HasActiveSchoolMembership):
        message = f"Requires school permission '{permission_code}'."

        def has_permission(self, request, view) -> bool:
            return super().has_permission(request, view) and permission_code in _school_permissions(
                request
            )

        def has_object_permission(self, request, view, obj) -> bool:
            return self.has_permission(request, view)

    return _SchoolPermission


class HasRoleDashboardPermission(HasActiveSchoolMembership):
    message = "You are not authorized to view this dashboard."

    def has_permission(self, request, view) -> bool:
        if not super().has_permission(request, view):
            return False
        role = getattr(request.active_membership, "role_definition", None)
        if role is None or not role.is_active or role.school_id != request.active_school.id:
            return False
        requested_dashboard = getattr(view, "dashboard_key", None)
        if requested_dashboard and role.dashboard_key != requested_dashboard:
            return False
        return f"dashboard.{role.dashboard_key}.view" in _school_permissions(request)


def has_school_role(*allowed_roles: str):
    """Legacy compatibility permission; new endpoints should use granular permissions."""

    class _RolePermission(HasActiveSchoolMembership):
        message = f"Requires one of the following school roles: {', '.join(allowed_roles)}."

        def has_permission(self, request, view) -> bool:
            if not super().has_permission(request, view):
                return False
            return request.active_membership.role in allowed_roles

    return _RolePermission
