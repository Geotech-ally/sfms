from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.approvals.models import ApprovalRule
from apps.accounts.models import User
from apps.expenses.models import ExpenseCategory, ExpenseRequest
from apps.schools.models import School, SchoolMembership, SchoolRole, SchoolStatus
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
            email="teacher@example.test",
            password="SecurePassword!123",
            full_name="Test Teacher",
        )
        self.membership = SchoolMembership.objects.create(
            user=self.teacher,
            school=self.school,
            role=SchoolRole.TEACHER,
            is_active=True,
        )
        self.client = APIClient()
        self.client.force_authenticate(self.teacher)

    def test_database_role_permissions_are_returned_by_me_endpoint(self):
        response = self.client.get(reverse("accounts:me"))
        assert response.status_code == 200
        membership = response.data["memberships"][0]
        assert membership["role"] == SchoolRole.TEACHER
        assert membership["dashboard_key"] == "teacher"
        assert "academics.view" in membership["permissions"]
        assert "dashboard.teacher.view" in membership["permissions"]
        assert "payments.record" not in membership["permissions"]

    def test_teacher_cannot_read_financial_api(self):
        response = self.client.get(
            reverse("accounting:trial-balance"),
            HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        assert response.status_code == 403

    def test_role_dashboard_is_scoped_to_assigned_role(self):
        response = self.client.get(
            reverse("reporting:role-dashboard", kwargs={"dashboard_key": "teacher"}),
            HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        assert response.status_code == 200, response.data
        assert response.data["dashboard_key"] == "teacher"

        forbidden = self.client.get(
            reverse("reporting:role-dashboard", kwargs={"dashboard_key": "principal"}),
            HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        assert forbidden.status_code == 403

    def test_inactive_membership_is_denied(self):
        self.membership.is_active = False
        self.membership.save(update_fields=["is_active", "updated_at"])
        response = self.client.get(
            reverse("reporting:role-dashboard", kwargs={"dashboard_key": "teacher"}),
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
            reverse("reporting:role-dashboard", kwargs={"dashboard_key": "teacher"}),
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

    def test_cashier_cannot_view_accounting_or_approve_expenses(self):
        cashier = User.objects.create_user(
            email="cashier@example.test",
            password="SecurePassword!123",
            full_name="Cashier",
        )
        SchoolMembership.objects.create(
            user=cashier,
            school=self.school,
            role=SchoolRole.CASHIER,
            is_active=True,
        )
        self.client.force_authenticate(cashier)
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

    def test_parent_sees_only_linked_students(self):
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
        unrelated_student = Student.objects.create(
            school=self.school,
            admission_number="OTHER-001",
            first_name="Other",
            last_name="Student",
        )
        StudentGuardian.objects.create(
            school=self.school,
            student=linked_student,
            guardian=guardian,
        )
        self.client.force_authenticate(parent)
        response = self.client.get(
            reverse("students:student-list"),
            HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        assert response.status_code == 200
        admissions = {student["admission_number"] for student in response.data["results"]}
        assert admissions == {"LINKED-001"}
        assert unrelated_student.admission_number not in admissions
