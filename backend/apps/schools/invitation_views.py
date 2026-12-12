from django.db import transaction
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.auth_views import _send_account_action_email
from apps.accounts.models import User
from apps.audit.services import record_audit_event
from apps.rbac.models import RoleDefinition, RoleScope
from apps.schools.models import School, SchoolMembership
from apps.schools.role_assignments import ensure_role_capacity
from apps.tenants.permissions import _school_permissions, has_school_permission


class SchoolInvitationSerializer(serializers.Serializer):
    email = serializers.EmailField()
    full_name = serializers.CharField(max_length=255)
    phone_number = serializers.CharField(
        max_length=20, required=False, allow_blank=True
    )
    role = serializers.CharField(max_length=32)

    def validate(self, attrs):
        request = self.context["request"]
        if attrs["email"].strip().casefold() == request.user.email.casefold():
            raise serializers.ValidationError(
                {"email": "You cannot invite yourself or elevate your own membership."}
            )
        role = RoleDefinition.objects.filter(
            school=request.active_school,
            scope=RoleScope.SCHOOL,
            code=attrs["role"],
            is_active=True,
        ).first()
        if role is None:
            raise serializers.ValidationError(
                {"role": "Select an active role in this school."}
            )

        actor_permissions = _school_permissions(request)
        role_permissions = set(
            role.permissions.filter(is_active=True).values_list("code", flat=True)
        )
        if not role.is_system and not role_permissions.issubset(actor_permissions):
            raise serializers.ValidationError(
                {"role": "You cannot assign a role with permissions you do not hold."}
            )
        attrs["role_definition"] = role
        attrs["email"] = attrs["email"].strip()
        return attrs


class SchoolInvitationView(APIView):
    permission_classes = [IsAuthenticated, has_school_permission("roles.assign")]

    @transaction.atomic
    def post(self, request):
        serializer = SchoolInvitationSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        School.objects.select_for_update().get(pk=request.active_school.pk)
        ensure_role_capacity(request.active_school, [data["role_definition"].code])
        user = User.objects.filter(email__iexact=data["email"]).first()
        created = user is None
        if created:
            user = User.objects.create_user(
                email=data["email"],
                full_name=data["full_name"],
                phone_number=data.get("phone_number", ""),
                is_active=False,
                pending_activation=True,
            )
        existing_membership = SchoolMembership.objects.filter(
            user=user,
            school=request.active_school,
        ).first()
        if existing_membership:
            return Response(
                {"detail": "This user already has a membership in the active school."},
                status=status.HTTP_409_CONFLICT,
            )

        role = data["role_definition"]
        is_default = not user.school_memberships.filter(
            is_active=True, is_default=True
        ).exists()
        membership = SchoolMembership.objects.create(
            user=user,
            school=request.active_school,
            role=role.code,
            role_definition=role,
            is_active=True,
            is_default=is_default,
        )

        if not user.is_active and user.pending_activation:
            _send_account_action_email(user, activation=True)

        record_audit_event(
            actor=request.user,
            school=request.active_school,
            action="ACCOUNT_INVITED",
            resource_type="SchoolMembership",
            resource_id=str(membership.id),
            request=request,
            metadata={"role": role.code, "new_account": created},
        )
        return Response(
            {
                "detail": (
                    "Invitation sent. The user must activate their account before signing in."
                    if not user.is_active and user.pending_activation
                    else "Existing user added to the school."
                )
            },
            status=status.HTTP_201_CREATED,
        )
