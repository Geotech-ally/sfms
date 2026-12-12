from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.approvals.models import ApprovalRule
from apps.expenses.models import ExpenseCategory, ExpenseRequest
from apps.rbac.defaults import SCHOOL_ROLE_DEFAULTS
from apps.rbac.models import RoleDefinition, get_school_permission_codes
from apps.schools.models import (
    School,
    SchoolMembership,
    SchoolMembershipRoleAssignment,
    SchoolRole,
    SchoolStatus,
)
from apps.students.models import Guardian, Student, StudentGuardian


@pytest.mark.django_db
class TestDatabaseBackedRolePermissions:
    def setup_method(self):
        self.school = School.objects.create(
            name="RBAC Test School",
            code="RBAC-TEST",
            email="rbac@example.test",
            status=SchoolStatus.ACTIVE,
        )
        self.teacher = User.objects.create_user(
            email="assistant@example.test",
            password="SecurePassword!123",
            full_name="Test Finance Assistant",
        )
        self.membership = SchoolMembership.objects.create(
            user=self.teacher,
            school=self.school,
            role=SchoolRole.FINANCE_ASSISTANT,
            is_active=True,
        )
        self.client = APIClient()
        self.client.force_authenticate(self.teacher)

    def test_database_role_permissions_are_returned_by_me_endpoint(self):
        response = self.client.get(reverse("accounts:me"))
        assert response.status_code == 200
        membership = response.data["memberships"][0]
        assert membership["role"] == SchoolRole.FINANCE_ASSISTANT
        assert membership["dashboard_key"] == "finance_assistant"
        assert "payments.record" in membership["permissions"]
        assert "dashboard.finance_assistant.view" in membership["permissions"]
        assert "payments.record" in membership["permissions"]
        assert "accounting.view" not in membership["permissions"]

    def test_teacher_cannot_read_financial_api(self):
        response = self.client.get(
            reverse("accounting:trial-balance"),
            HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        assert response.status_code == 403

    def test_role_dashboard_is_scoped_to_assigned_role(self):
        response = self.client.get(
            reverse("reporting:role-dashboard", kwargs={"dashboard_key": "finance_assistant"}),
            HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        assert response.status_code == 200, response.data
        assert response.data["dashboard_key"] == "finance_assistant"

        forbidden = self.client.get(
            reverse("reporting:role-dashboard", kwargs={"dashboard_key": "principal"}),
            HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        assert forbidden.status_code == 403

    def test_inactive_membership_is_denied(self):
        self.membership.is_active = False
        self.membership.save(update_fields=["is_active", "updated_at"])
        response = self.client.get(
            reverse("reporting:role-dashboard", kwargs={"dashboard_key": "finance_assistant"}),
            HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        assert response.status_code == 403

    def test_another_school_cannot_be_selected(self):
        other_school = School.objects.create(
            name="Other School",
            code="RBAC-OTHER",
            email="other@example.test",
            status=SchoolStatus.ACTIVE,
        )
        response = self.client.get(
            reverse("reporting:role-dashboard", kwargs={"dashboard_key": "finance_assistant"}),
            HTTP_X_SCHOOL_ID=str(other_school.id),
        )
        assert response.status_code == 403

    def test_platform_role_does_not_grant_school_finance_access(self):
        platform_user = User.objects.create_superuser(
            email="platform@example.test",
            password="SecurePassword!123",
            full_name="Platform Operator",
        )
        self.client.force_authenticate(platform_user)
        response = self.client.get(
            reverse("accounting:trial-balance"),
            HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        assert response.status_code == 403

    def test_non_admin_cannot_assign_roles_or_elevate_self(self):
        response = self.client.post(
            reverse("schools:school-memberships"),
            {"user": str(self.teacher.id), "role": SchoolRole.PRINCIPAL},
            format="json",
            HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        assert response.status_code == 403

    def test_school_admin_cannot_elevate_own_membership(self):
        admin = User.objects.create_user(
            email="admin@example.test",
            password="SecurePassword!123",
            full_name="School Admin",
        )
        SchoolMembership.objects.create(
            user=admin,
            school=self.school,
            role=SchoolRole.SCHOOL_ADMIN,
            is_active=True,
        )
        self.client.force_authenticate(admin)
        response = self.client.post(
            reverse("schools:school-memberships"),
            {"user": str(admin.id), "role": SchoolRole.PRINCIPAL},
            format="json",
            HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        assert response.status_code == 400

    def test_school_admin_can_assign_predefined_role_to_another_user(self):
        admin = User.objects.create_user(
            email="role-manager@example.test",
            password="SecurePassword!123",
            full_name="Role Manager",
        )
        target = User.objects.create_user(
            email="target@example.test",
            password="SecurePassword!123",
            full_name="Target User",
        )
        SchoolMembership.objects.create(
            user=admin,
            school=self.school,
            role=SchoolRole.SCHOOL_ADMIN,
            is_active=True,
        )
        self.client.force_authenticate(admin)
        response = self.client.post(
            reverse("schools:school-memberships"),
            {"user": str(target.id), "role": SchoolRole.PRINCIPAL},
            format="json",
            HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        assert response.status_code == 201, response.data
        assert SchoolMembership.objects.get(user=target, school=self.school).role == SchoolRole.PRINCIPAL

        second_target = User.objects.create_user(
            email="second-principal@example.test",
            password="SecurePassword!123",
            full_name="Second Principal",
        )
        duplicate = self.client.post(
            reverse("schools:school-memberships"),
            {"user": str(second_target.id), "role": SchoolRole.PRINCIPAL},
            format="json",
            HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        assert duplicate.status_code == 400

    def test_finance_assistant_cannot_view_accounting_or_approve_expenses(self):
        assistant = User.objects.create_user(
            email="finance-assistant@example.test",
            password="SecurePassword!123",
            full_name="Finance Assistant",
        )
        SchoolMembership.objects.create(
            user=assistant,
            school=self.school,
            role=SchoolRole.FINANCE_ASSISTANT,
            is_active=True,
        )
        self.client.force_authenticate(assistant)
        response = self.client.get(
            reverse("accounting:trial-balance"),
            HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        assert response.status_code == 403
        response = self.client.post(
            reverse(
                "expenses:expense-request-decide",
                kwargs={"pk": "00000000-0000-0000-0000-000000000001"},
            ),
            {"decision": "APPROVED"},
            format="json",
            HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        assert response.status_code == 403

    def test_principal_cannot_approve_own_submitted_expense(self):
        principal = User.objects.create_user(
            email="principal@example.test",
            password="SecurePassword!123",
            full_name="Principal",
        )
        SchoolMembership.objects.create(
            user=principal,
            school=self.school,
            role=SchoolRole.PRINCIPAL,
            is_active=True,
        )
        category = ExpenseCategory.objects.create(
            school=self.school,
            name="Supplies",
            code="SUPPLIES",
        )
        expense = ExpenseRequest.objects.create(
            school=self.school,
            reference="EXP-001",
            category=category,
            description="Classroom supplies",
            amount=Decimal("100.00"),
            expense_date=date(2026, 1, 15),
            initiated_by=principal,
        )
        ApprovalRule.objects.create(
            school=self.school,
            resource_type="ExpenseRequest",
            min_amount=Decimal("0.00"),
            required_role=SchoolRole.PRINCIPAL,
        )
        self.client.force_authenticate(principal)
        response = self.client.post(
            reverse("expenses:expense-request-decide", kwargs={"pk": expense.id}),
            {"decision": "APPROVED"},
            format="json",
            HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        assert response.status_code == 403
        assert "Maker-checker" in response.data["detail"]

    def test_accountant_can_post_but_auditor_and_assistant_cannot(self):
        accountant = User.objects.create_user(
            email="journal-accountant@example.test",
            password="SecurePassword!123",
            full_name="Journal Accountant",
        )
        SchoolMembership.objects.create(
            user=accountant,
            school=self.school,
            role=SchoolRole.ACCOUNTANT,
        )
        self.client.force_authenticate(accountant)
        allowed_to_post = self.client.post(
            "/api/v1/accounting/journals/post/",
            {},
            format="json",
            HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        assert allowed_to_post.status_code == 400

        auditor = User.objects.create_user(
            email="read-only-auditor@example.test",
            password="SecurePassword!123",
            full_name="Read Only Auditor",
        )
        SchoolMembership.objects.create(
            user=auditor,
            school=self.school,
            role=SchoolRole.AUDITOR,
        )
        self.client.force_authenticate(auditor)
        denied = self.client.post(
            "/api/v1/accounting/journals/post/",
            {},
            format="json",
            HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        assert denied.status_code == 403

        assistant = User.objects.create_user(
            email="restricted-assistant@example.test",
            password="SecurePassword!123",
            full_name="Restricted Assistant",
        )
        SchoolMembership.objects.create(
            user=assistant,
            school=self.school,
            role=SchoolRole.FINANCE_ASSISTANT,
        )
        self.client.force_authenticate(assistant)
        denied = self.client.post(
            "/api/v1/accounting/journals/post/",
            {},
            format="json",
            HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        assert denied.status_code == 403

    def test_school_admin_does_not_get_financial_access_by_default(self):
        admin = User.objects.create_user(
            email="school-admin@example.test",
            password="SecurePassword!123",
            full_name="School Admin",
        )
        SchoolMembership.objects.create(
            user=admin,
            school=self.school,
            role=SchoolRole.SCHOOL_ADMIN,
            is_active=True,
        )
        self.client.force_authenticate(admin)
        response = self.client.get(
            reverse("accounting:trial-balance"),
            HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        assert response.status_code == 403

    def test_only_core_roles_are_active_defaults(self):
        assert set(SCHOOL_ROLE_DEFAULTS) == {
            "SCHOOL_ADMIN",
            "PRINCIPAL",
            "BURSAR",
            "ACCOUNTANT",
            "FINANCE_ASSISTANT",
            "AUDITOR",
        }
        active_codes = set(
            self.school.role_definitions.filter(is_active=True).values_list(
                "code", flat=True
            )
        )
        assert active_codes == set(SCHOOL_ROLE_DEFAULTS)

    def test_secondary_roles_union_permissions_and_are_audited(self):
        admin = User.objects.create_user(
            email="secondary-role-admin@example.test",
            password="SecurePassword!123",
            full_name="Role Admin",
        )
        SchoolMembership.objects.create(
            user=admin,
            school=self.school,
            role=SchoolRole.SCHOOL_ADMIN,
        )
        self.client.force_authenticate(admin)
        response = self.client.patch(
            reverse(
                "schools:school-membership-detail",
                kwargs={"pk": self.membership.id},
            ),
            {
                "role": SchoolRole.FINANCE_ASSISTANT,
                "additional_roles": [SchoolRole.ACCOUNTANT],
            },
            format="json",
            HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        assert response.status_code == 200, response.data
        self.membership.refresh_from_db()
        permissions = get_school_permission_codes(self.membership)
        assert "payments.record" in permissions
        assert "accounting.journal.post" in permissions
        assert SchoolMembershipRoleAssignment.objects.filter(
            membership=self.membership,
            role_definition__code=SchoolRole.ACCOUNTANT,
            assigned_by=admin,
            revoked_at__isnull=True,
        ).exists()

    def test_self_elevation_and_cross_school_role_assignment_are_rejected(self):
        admin = User.objects.create_user(
            email="role-owner@example.test",
            password="SecurePassword!123",
            full_name="Role Owner",
        )
        membership = SchoolMembership.objects.create(
            user=admin,
            school=self.school,
            role=SchoolRole.SCHOOL_ADMIN,
        )
        self.client.force_authenticate(admin)
        self_elevation = self.client.patch(
            reverse(
                "schools:school-membership-detail",
                kwargs={"pk": membership.id},
            ),
            {
                "role": SchoolRole.SCHOOL_ADMIN,
                "additional_roles": [SchoolRole.ACCOUNTANT],
            },
            format="json",
            HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        assert self_elevation.status_code == 400

        other_school = School.objects.create(
            name="Role Assignment Other",
            code="ROLE-OTHER",
            email="role-other@example.test",
            status=SchoolStatus.ACTIVE,
        )
        target = User.objects.create_user(
            email="role-target@example.test",
            password="SecurePassword!123",
            full_name="Role Target",
        )
        target_membership = SchoolMembership.objects.create(
            user=target,
            school=other_school,
            role=SchoolRole.FINANCE_ASSISTANT,
        )
        cross_school = self.client.patch(
            reverse(
                "schools:school-membership-detail",
                kwargs={"pk": target_membership.id},
            ),
            {"additional_roles": [SchoolRole.ACCOUNTANT]},
            format="json",
            HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        assert cross_school.status_code == 404

    def test_retired_role_membership_is_preserved_but_has_no_permissions(self):
        retired_role = RoleDefinition.objects.create(
            school=self.school,
            scope="SCHOOL",
            code="CASHIER",
            name="Cashier (deprecated)",
            dashboard_key="cashier",
            is_system=True,
            is_active=False,
        )
        historical_user = User.objects.create_user(
            email="historical-cashier@example.test",
            password="SecurePassword!123",
            full_name="Historical Cashier",
        )
        historical_membership = SchoolMembership.objects.create(
            user=historical_user,
            school=self.school,
            role=SchoolRole.CASHIER,
            role_definition=retired_role,
        )
        assert SchoolMembership.objects.filter(pk=historical_membership.pk).exists()
        assert not get_school_permission_codes(historical_membership)

        manager = User.objects.create_user(
            email="history-manager@example.test",
            password="SecurePassword!123",
            full_name="History Manager",
        )
        SchoolMembership.objects.create(
            user=manager,
            school=self.school,
            role=SchoolRole.SCHOOL_ADMIN,
        )
        self.client.force_authenticate(manager)
        response = self.client.patch(
            reverse(
                "schools:school-membership-detail",
                kwargs={"pk": historical_membership.id},
            ),
            {"role": SchoolRole.FINANCE_ASSISTANT, "additional_roles": []},
            format="json",
            HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        assert response.status_code == 200, response.data
        historical_membership.refresh_from_db()
        assert historical_membership.role == SchoolRole.FINANCE_ASSISTANT
        assert not retired_role.is_active

    def test_parent_portal_is_not_a_default_active_role(self):
        parent = User.objects.create_user(
            email="parent@example.test",
            password="SecurePassword!123",
            full_name="Parent",
        )
        SchoolMembership.objects.create(
            user=parent,
            school=self.school,
            role=SchoolRole.PARENT,
            is_active=True,
        )
        from apps.tenants.context import tenant_context

        with tenant_context(self.school.id):
            guardian = Guardian.objects.create(
                school=self.school,
                user=parent,
                full_name="Parent",
                phone_number="+254700000000",
            )
            linked_student = Student.objects.create(
                school=self.school,
                admission_number="LINKED-001",
                first_name="Linked",
                last_name="Student",
            )
            StudentGuardian.objects.create(
                school=self.school,
                student=linked_student,
                guardian=guardian,
            )
        self.client.force_authenticate(parent)
        profile = self.client.get(reverse("accounts:me"))
        assert profile.data["memberships"][0]["permissions"] == []
        response = self.client.get(
            reverse("students:student-list"),
            HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        assert response.status_code == 403
        with tenant_context(self.school.id):
            assert StudentGuardian.objects.filter(
                school=self.school,
                student=linked_student,
                guardian=guardian,
            ).exists()
