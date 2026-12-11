from django.db import transaction
from rest_framework import generics, status, viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.auth_views import _send_account_action_email
from apps.accounts.models import User
from apps.audit.services import record_audit_event
from apps.rbac.models import RoleDefinition, RoleScope
from apps.rbac.services import ensure_school_roles
from apps.schools.models import School, SchoolMembership
from apps.schools.serializers import (
    SchoolMembershipSerializer,
    SchoolOnboardingSerializer,
    SchoolRoleDefinitionSerializer,
    SchoolSerializer,
)
from apps.tenants.permissions import (
    IsPlatformAdmin,
    has_platform_permission,
    has_school_permission,
)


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


class PlatformSchoolOnboardingView(APIView):
    permission_classes = [has_platform_permission("platform.schools.manage")]

    @transaction.atomic
    def post(self, request):
        serializer = SchoolOnboardingSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        school = data["school"]
        if School.objects.filter(code__iexact=school["code"]).exists():
            return Response(
                {"detail": "A school with this code already exists."}, status=409
            )

        user = User.objects.filter(email__iexact=data["administrator_email"]).first()
        if (
            user
            and SchoolMembership.objects.filter(
                user=user, school__code__iexact=school["code"]
            ).exists()
        ):
            return Response(
                {"detail": "This administrator already has a school membership."},
                status=status.HTTP_409_CONFLICT,
            )

        school_record = School.objects.create(**school)
        ensure_school_roles(school_record)
        created = user is None
        if created:
            user = User.objects.create_user(
                email=data["administrator_email"],
                full_name=data["administrator_full_name"],
                phone_number=data.get("administrator_phone_number", ""),
                is_active=False,
            )

        school_admin_role = RoleDefinition.objects.get(
            school=school_record,
            scope=RoleScope.SCHOOL,
            code="SCHOOL_ADMIN",
            is_active=True,
        )
        membership = SchoolMembership.objects.create(
            user=user,
            school=school_record,
            role=school_admin_role.code,
            role_definition=school_admin_role,
            is_active=True,
            is_default=not user.school_memberships.filter(
                is_active=True, is_default=True
            ).exists(),
        )
        if not user.is_active:
            _send_account_action_email(user, activation=True)

        record_audit_event(
            actor=request.user,
            school=school_record,
            action="SCHOOL_ONBOARDED",
            resource_type="School",
            resource_id=str(school_record.id),
            request=request,
            metadata={
                "administrator_membership_id": str(membership.id),
                "new_account": created,
            },
        )
        return Response(
            {
                "school_id": str(school_record.id),
                "school_name": school_record.name,
                "administrator_email": user.email,
                "detail": (
                    "School created. The administrator must activate their account before signing in."
                    if not user.is_active
                    else "School created and the existing user was assigned as its administrator."
                ),
            },
            status=status.HTTP_201_CREATED,
        )


class SchoolRoleDefinitionViewSet(viewsets.ModelViewSet):
    serializer_class = SchoolRoleDefinitionSerializer
    http_method_names = ["get", "post", "head", "options"]

    def get_permissions(self):
        required = "roles.assign" if self.request.method == "POST" else "roles.view"
        return [has_school_permission(required)()]

    def get_queryset(self):
        return RoleDefinition.objects.filter(
            school=self.request.active_school,
            scope=RoleScope.SCHOOL,
            is_active=True,
        ).prefetch_related("permissions")


class SchoolMembershipListCreateView(generics.ListCreateAPIView):
    """Lists or adds memberships strictly within the verified active school."""

    serializer_class = SchoolMembershipSerializer
    permission_classes = [has_school_permission("roles.assign")]

    def get_queryset(self):
        return SchoolMembership.objects.select_related(
            "user", "role_definition"
        ).filter(school=self.request.active_school)

    def perform_create(self, serializer):
        membership = serializer.save(school=self.request.active_school)
        record_audit_event(
            actor=self.request.user,
            school=self.request.active_school,
            action="MEMBERSHIP_CREATED",
            resource_type="SchoolMembership",
            resource_id=str(membership.id),
            request=self.request,
            metadata={
                "target_user_id": str(membership.user_id),
                "role": membership.role,
            },
        )
