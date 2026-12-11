from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.serializers import MeSerializer
from apps.audit.models import AuditLog
from apps.schools.models import SchoolMembership, SchoolStatus


class SchoolSelectionSerializer(serializers.Serializer):
    school_id = serializers.UUIDField()


class MeView(APIView):
    """Returns the authenticated user's profile and active school memberships."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        serializer = MeSerializer(request.user)
        return Response(serializer.data)


class SelectSchoolView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = SchoolSelectionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        membership = (
            SchoolMembership.objects.select_related("school", "role_definition")
            .filter(
                user=request.user,
                school_id=serializer.validated_data["school_id"],
                is_active=True,
                role_definition__is_active=True,
                school__status__in=[SchoolStatus.ACTIVE, SchoolStatus.ONBOARDING],
            )
            .first()
        )
        if membership is None:
            return Response(
                {"detail": "No active membership exists for the selected school."},
                status=403,
            )
        AuditLog.objects.create(
            actor=request.user,
            school=membership.school,
            action="AUTH_SCHOOL_SELECTED",
            resource_type="SchoolMembership",
            resource_id=str(membership.id),
            ip_address=request.META.get("REMOTE_ADDR") or None,
            user_agent=(request.META.get("HTTP_USER_AGENT") or "")[:512],
        )
        return Response(MeSerializer(request.user).data)
