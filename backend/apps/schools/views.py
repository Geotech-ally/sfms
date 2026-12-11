from rest_framework import generics
from rest_framework.permissions import IsAuthenticated

from apps.audit.services import record_audit_event
from apps.schools.models import School, SchoolMembership, SchoolRole
from apps.schools.serializers import SchoolMembershipSerializer, SchoolSerializer
from apps.tenants.permissions import IsPlatformAdmin, has_school_role


class MySchoolsListView(generics.ListAPIView):
    """Lists only schools where the authenticated user holds an active membership."""

    serializer_class = SchoolSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return School.objects.filter(
            memberships__user=self.request.user,
            memberships__is_active=True,
        ).distinct()


class PlatformSchoolCreateView(generics.CreateAPIView):
    """Platform-admin endpoint to register a new tenant school."""

    serializer_class = SchoolSerializer
    permission_classes = [IsPlatformAdmin]

    def perform_create(self, serializer):
        school = serializer.save()
        record_audit_event(
            actor=self.request.user,
            school=school,
            action="SCHOOL_CREATED",
            resource_type="School",
            resource_id=str(school.id),
            request=self.request,
            metadata={"code": school.code, "name": school.name},
        )


class SchoolMembershipListCreateView(generics.ListCreateAPIView):
    """Lists or adds memberships strictly within the verified active school."""

    serializer_class = SchoolMembershipSerializer
    permission_classes = [has_school_role(SchoolRole.SCHOOL_ADMIN, SchoolRole.PRINCIPAL)]

    def get_queryset(self):
        return SchoolMembership.objects.select_related("user").filter(
            school=self.request.active_school
        )

    def perform_create(self, serializer):
        membership = serializer.save(school=self.request.active_school)
        record_audit_event(
            actor=self.request.user,
            school=self.request.active_school,
            action="MEMBERSHIP_CREATED",
            resource_type="SchoolMembership",
            resource_id=str(membership.id),
            request=self.request,
            metadata={"target_user_id": str(membership.user_id), "role": membership.role},
        )
