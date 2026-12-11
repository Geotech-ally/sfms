from rest_framework.permissions import BasePermission


class IsPlatformAdmin(BasePermission):
    """Allows access only to verified SaaS platform administrators."""

    def has_permission(self, request, view) -> bool:
        return bool(
            request.user
            and request.user.is_authenticated
            and getattr(request.user, "is_platform_admin", False)
        )


class HasActiveSchoolMembership(BasePermission):
    """Requires an authenticated user with a verified active SchoolMembership bound to the request."""

    message = "An active school context (verified via X-School-ID membership) is required."

    def has_permission(self, request, view) -> bool:
        return bool(
            request.user
            and request.user.is_authenticated
            and getattr(request, "active_membership", None) is not None
        )


def has_school_role(*allowed_roles: str):
    """Factory returning a DRF permission class enforcing specific school roles."""

    class _RolePermission(HasActiveSchoolMembership):
        message = f"Requires one of the following school roles: {', '.join(allowed_roles)}."

        def has_permission(self, request, view) -> bool:
            if not super().has_permission(request, view):
                return False
            return request.active_membership.role in allowed_roles

    return _RolePermission
