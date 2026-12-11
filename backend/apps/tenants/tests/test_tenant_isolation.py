import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.audit.services import record_audit_event
from apps.schools.models import School, SchoolMembership, SchoolRole, SchoolStatus
from apps.tenants.context import get_current_school_id, tenant_context


@pytest.mark.django_db
class TestTenantIsolation:
    def setup_method(self):
        self.client = APIClient()
        self.school_a = School.objects.create(
            name="Siaya High School",
            code="SIAYA001",
            email="finance@siayahigh.ac.ke",
            status=SchoolStatus.ACTIVE,
        )
        self.school_b = School.objects.create(
            name="Bondo Boys Secondary",
            code="BONDO002",
            email="finance@bondoboys.ac.ke",
            status=SchoolStatus.ACTIVE,
        )
        self.user_a = User.objects.create_user(
            email="bursar@siayahigh.ac.ke",
            password="StrongPassword!1234",
            full_name="Jane Otieno",
        )
        SchoolMembership.objects.create(
            user=self.user_a,
            school=self.school_a,
            role=SchoolRole.SCHOOL_ADMIN,
            is_active=True,
        )

    def test_forged_school_header_is_rejected(self):
        self.client.force_authenticate(user=self.user_a)
        url = reverse("schools:school-memberships")
        response = self.client.get(url, HTTP_X_SCHOOL_ID=str(self.school_b.id))
        assert response.status_code == 403

    def test_verified_school_header_allows_own_school_only(self):
        self.client.force_authenticate(user=self.user_a)
        profile = self.client.get(reverse("accounts:me"))
        assert "roles.assign" in profile.data["memberships"][0]["permissions"]
        url = reverse("schools:school-memberships")
        response = self.client.get(url, HTTP_X_SCHOOL_ID=str(self.school_a.id))
        assert response.status_code == 200, response.data
        assert len(response.data["results"]) == 1

    def test_tenant_context_clears_after_exit(self):
        assert get_current_school_id() is None
        with tenant_context(self.school_a.id):
            assert get_current_school_id() == self.school_a.id
        assert get_current_school_id() is None

    def test_audit_log_is_immutable(self):
        log = record_audit_event(
            actor=self.user_a,
            school=self.school_a,
            action="TEST_EVENT",
            resource_type="School",
            resource_id=str(self.school_a.id),
        )
        log.action = "TAMPERED"
        with pytest.raises(PermissionError):
            log.save()
        with pytest.raises(PermissionError):
            log.delete()
        assert AuditLog.objects.filter(id=log.id, action="TEST_EVENT").exists()
