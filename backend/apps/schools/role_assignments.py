from django.db.models import Q
from rest_framework.exceptions import ValidationError

from apps.schools.models import SchoolMembership

SINGLETON_SCHOOL_ROLES = frozenset({"PRINCIPAL", "BURSAR", "ACCOUNTANT"})


def ensure_role_capacity(school, role_codes, *, exclude_membership_id=None):
    codes = set(role_codes) & SINGLETON_SCHOOL_ROLES
    for code in codes:
        memberships = SchoolMembership.objects.filter(
            school=school,
            is_active=True,
        ).filter(
            Q(role_definition__code=code, role_definition__is_active=True)
            | Q(
                additional_role_assignments__role_definition__code=code,
                additional_role_assignments__role_definition__is_active=True,
                additional_role_assignments__revoked_at__isnull=True,
            )
        )
        if exclude_membership_id is not None:
            memberships = memberships.exclude(pk=exclude_membership_id)
        if memberships.exists():
            raise ValidationError(
                {"roles": f"The {code} role is already assigned in this school."}
            )
