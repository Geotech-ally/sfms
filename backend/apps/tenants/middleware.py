from uuid import UUID

from django.db import connection
from django.http import JsonResponse

from apps.schools.models import SchoolMembership
from apps.tenants.context import clear_current_school_id, set_current_school_id


class TenantContextMiddleware:
    """
    Derives active school context strictly from verified SchoolMembership.
    Never trusts X-School-ID alone as proof of authorization.
    Clears context on response to prevent connection-pool or worker leakage.
    """

    HEADER_NAME = "HTTP_X_SCHOOL_ID"

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        clear_current_school_id()
        request.active_school = None
        request.active_membership = None

        try:
            user = getattr(request, "user", None)
            requested_school_raw = request.META.get(self.HEADER_NAME)

            if user and user.is_authenticated and requested_school_raw:
                try:
                    requested_school_id = UUID(str(requested_school_raw))
                except ValueError:
                    return JsonResponse(
                        {"detail": "Invalid X-School-ID UUID format."},
                        status=400,
                    )

                membership = (
                    SchoolMembership.objects.select_related("school")
                    .filter(
                        user=user,
                        school_id=requested_school_id,
                        is_active=True,
                        school__status__in=["ACTIVE", "ONBOARDING"],
                    )
                    .first()
                )
                if membership is None:
                    return JsonResponse(
                        {"detail": "You do not have active membership in the requested school."},
                        status=403,
                    )

                set_current_school_id(membership.school_id)
                request.active_school = membership.school
                request.active_membership = membership
                self._bind_postgres_rls_context(membership.school_id)

            return self.get_response(request)
        finally:
            clear_current_school_id()

    @staticmethod
    def _bind_postgres_rls_context(school_id: UUID) -> None:
        if connection.vendor == "postgresql":
            with connection.cursor() as cursor:
                cursor.execute("SET LOCAL app.current_school_id = %s", [str(school_id)])
