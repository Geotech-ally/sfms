import pytest
from apps.academics.models import ClassStaffAssignment
from apps.accounts.models import User
from apps.rbac.models import get_platform_permission_codes
from apps.schools.models import School, SchoolMembership, SchoolRole
from apps.students.models import Guardian, StudentGuardian
from apps.tenants.context import tenant_context
from django.core.management import call_command
from django.test import override_settings


@pytest.mark.django_db
@override_settings(DEBUG=True)
def test_seed_demo_data_creates_all_role_logins_and_is_idempotent(monkeypatch):
    password = "LocalTesting!2026"
    monkeypatch.setenv("SFMS_DEMO_PASSWORD", password)

    call_command("seed_demo_data", verbosity=0)

    expected_roles = {
        "schooladmin@siayahigh.ac.ke": SchoolRole.SCHOOL_ADMIN,
        "principal@siayahigh.ac.ke": SchoolRole.PRINCIPAL,
        "deputy@siayahigh.ac.ke": SchoolRole.DEPUTY_PRINCIPAL,
        "bursar@siayahigh.ac.ke": SchoolRole.BURSAR,
        "accountant@siayahigh.ac.ke": SchoolRole.ACCOUNTANT,
        "cashier@siayahigh.ac.ke": SchoolRole.CASHIER,
        "teacher@siayahigh.ac.ke": SchoolRole.TEACHER,
        "accounts.clerk@siayahigh.ac.ke": SchoolRole.ACCOUNTS_CLERK,
        "auditor@siayahigh.ac.ke": SchoolRole.AUDITOR,
        "parent@siayahigh.ac.ke": SchoolRole.PARENT,
    }
    school = School.objects.get(code="SIAYA-DEMO-01")
    for email, role in expected_roles.items():
        user = User.objects.get(email=email)
        assert user.check_password(password)
        assert SchoolMembership.objects.get(user=user, school=school).role == role

    platform_admin = User.objects.get(email="platformadmin@siayahigh.ac.ke")
    assert platform_admin.check_password(password)
    assert platform_admin.is_platform_admin
    assert not platform_admin.is_superuser
    assert "platform.usage.view" in get_platform_permission_codes(platform_admin)
    assert not SchoolMembership.objects.filter(user=platform_admin).exists()

    parent = User.objects.get(email="parent@siayahigh.ac.ke")
    with tenant_context(school.id):
        guardian = Guardian.objects.get(school=school, user=parent)
        assert StudentGuardian.objects.filter(
            school=school,
            guardian=guardian,
            student__admission_number="ADM-2026-001",
        ).exists()
        assert (
            ClassStaffAssignment.objects.filter(school=school, is_active=True).count()
            == 2
        )

    call_command("seed_demo_data", verbosity=0)
    assert User.objects.count() == len(expected_roles) + 1
    assert SchoolMembership.objects.filter(school=school).count() == len(expected_roles)
