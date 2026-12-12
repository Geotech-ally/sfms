from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import pytest
from django.conf import settings as django_settings
from django.core import mail
from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework.throttling import ScopedRateThrottle
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from apps.accounts.models import User
from apps.accounts.security import hash_token
from apps.audit.models import AuditLog
from apps.schools.models import School, SchoolMembership, SchoolRole, SchoolStatus

PASSWORD = "InitialSecure!Password2046"


@pytest.fixture(autouse=True)
def high_test_throttle_rates(monkeypatch):
    cache.clear()
    rates = dict(django_settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"])
    rates.update(
        {
            "anon": "1000/minute",
            "login": "1000/minute",
            "token_refresh": "1000/minute",
            "password_reset": "1000/hour",
        }
    )
    rest_framework = {
        **django_settings.REST_FRAMEWORK,
        "DEFAULT_THROTTLE_RATES": rates,
    }
    with override_settings(REST_FRAMEWORK=rest_framework):
        monkeypatch.setattr(ScopedRateThrottle, "THROTTLE_RATES", rates)
        yield


@pytest.fixture
def auth_user(db):
    return User.objects.create_user(
        email="auth-test@example.test",
        password=PASSWORD,
        full_name="Auth Test User",
    )


def csrf_post(client, url, data):
    csrf_response = client.get(reverse("auth-csrf"))
    return client.post(
        url,
        data,
        format="json",
        HTTP_X_CSRFTOKEN=csrf_response.data["csrfToken"],
    )


@pytest.mark.django_db
def test_login_issues_access_and_httponly_refresh_without_exposing_refresh(auth_user):
    client = APIClient()
    response = csrf_post(
        client,
        reverse("auth-login"),
        {"email": auth_user.email, "password": PASSWORD},
    )

    assert response.status_code == 200
    assert set(response.data) == {"access"}
    assert response.cookies["sfms_refresh"]["httponly"]
    assert response.cookies["sfms_refresh"]["samesite"] == "Lax"
    assert response.cookies["sfms_refresh"]["path"] == "/api/v1/auth/"
    assert AuditLog.objects.filter(
        action="AUTH_LOGIN_SUCCEEDED", actor=auth_user
    ).exists()


@pytest.mark.django_db
@pytest.mark.parametrize("email", ["auth-test@example.test", "unknown@example.test"])
def test_invalid_password_or_unknown_email_has_generic_response(auth_user, email):
    response = csrf_post(
        APIClient(),
        reverse("auth-login"),
        {"email": email, "password": "WrongPassword!2046"},
    )

    assert response.status_code == 401
    assert response.data["detail"] == "Invalid email or password."
    assert AuditLog.objects.filter(action="AUTH_LOGIN_FAILED").exists()


@pytest.mark.django_db
def test_disabled_account_is_reported_only_after_correct_password(auth_user):
    auth_user.is_active = False
    auth_user.save(update_fields=["is_active"])

    invalid = csrf_post(
        APIClient(),
        reverse("auth-login"),
        {"email": auth_user.email, "password": "WrongPassword!2046"},
    )
    disabled = csrf_post(
        APIClient(),
        reverse("auth-login"),
        {"email": auth_user.email, "password": PASSWORD},
    )

    assert invalid.status_code == 401
    assert disabled.status_code == 403
    assert disabled.data["code"] == "account_disabled"


@pytest.mark.django_db
def test_csrf_is_required_for_login_when_browser_checks_are_enabled(auth_user):
    client = APIClient(enforce_csrf_checks=True)
    body = {"email": auth_user.email, "password": PASSWORD}
    denied = client.post(reverse("auth-login"), body, format="json")
    assert denied.status_code == 403

    csrf_response = client.get(reverse("auth-csrf"))
    allowed = client.post(
        reverse("auth-login"),
        body,
        format="json",
        HTTP_X_CSRFTOKEN=csrf_response.data["csrfToken"],
    )
    assert allowed.status_code == 200


@pytest.mark.django_db
def test_refresh_rotates_and_blacklists_previous_refresh(auth_user):
    client = APIClient()
    login = csrf_post(
        client,
        reverse("auth-login"),
        {"email": auth_user.email, "password": PASSWORD},
    )
    old_refresh = client.cookies["sfms_refresh"].value

    refreshed = csrf_post(client, reverse("token_refresh"), {})

    assert refreshed.status_code == 200
    assert refreshed.data["access"] != login.data["access"]
    new_refresh = client.cookies["sfms_refresh"].value
    assert new_refresh != old_refresh
    with pytest.raises(TokenError):
        RefreshToken(old_refresh)

    client.cookies["sfms_refresh"] = old_refresh
    replayed = csrf_post(client, reverse("token_refresh"), {})
    assert replayed.status_code == 401


@pytest.mark.django_db
def test_expired_refresh_token_is_rejected(auth_user):
    refresh = RefreshToken.for_user(auth_user)
    refresh.set_exp(lifetime=timedelta(seconds=-1))
    client = APIClient()
    client.cookies["sfms_refresh"] = str(refresh)

    response = csrf_post(client, reverse("token_refresh"), {})

    assert response.status_code == 401
    assert response.data["code"] == "session_expired"


@pytest.mark.django_db
def test_logout_revokes_refresh_token(auth_user):
    client = APIClient()
    login = csrf_post(
        client,
        reverse("auth-login"),
        {"email": auth_user.email, "password": PASSWORD},
    )
    old_refresh = client.cookies["sfms_refresh"].value
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")

    response = csrf_post(client, reverse("auth-logout"), {})
    assert response.status_code == 204
    assert response.cookies["sfms_refresh"]["max-age"] == 0

    client.cookies["sfms_refresh"] = old_refresh
    refreshed = csrf_post(client, reverse("token_refresh"), {})
    assert refreshed.status_code == 401


@pytest.mark.django_db
def test_expired_access_token_is_rejected(auth_user):
    token = AccessToken.for_user(auth_user)
    token.set_exp(lifetime=timedelta(seconds=-1))
    client = APIClient()
    response = client.get(
        reverse("accounts:me"),
        HTTP_AUTHORIZATION=f"Bearer {token}",
    )
    assert response.status_code == 401


@pytest.mark.django_db
def test_login_is_rate_limited_by_auth_specific_scope(auth_user):
    cache.clear()
    client = APIClient()
    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setitem(ScopedRateThrottle.THROTTLE_RATES, "login", "1/minute")
        first = csrf_post(
            client,
            reverse("auth-login"),
            {"email": auth_user.email, "password": "WrongPassword!2046"},
        )
        second = csrf_post(
            client,
            reverse("auth-login"),
            {"email": auth_user.email, "password": "WrongPassword!2046"},
        )
    assert first.status_code == 401
    assert second.status_code == 429


@pytest.mark.django_db
@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
def test_password_reset_is_generic_single_use_and_revokes_sessions(auth_user):
    client = APIClient()
    login = csrf_post(
        client,
        reverse("auth-login"),
        {"email": auth_user.email, "password": PASSWORD},
    )
    old_refresh = client.cookies["sfms_refresh"].value

    from django.test import TestCase

    with TestCase.captureOnCommitCallbacks(execute=True):
        reset_known = csrf_post(
            client,
            reverse("password-reset"),
            {"email": auth_user.email},
        )
        reset_unknown = csrf_post(
            client,
            reverse("password-reset"),
            {"email": "not-found@example.test"},
        )
    assert reset_known.status_code == reset_unknown.status_code == 202
    assert reset_known.data == reset_unknown.data
    query = parse_qs(urlparse(mail.outbox[-1].body.splitlines()[2]).fragment)
    payload = {
        "uid": query["uid"][0],
        "token": query["token"][0],
        "password": "ACompletelyNew!Password2046",
    }

    completed = csrf_post(client, reverse("password-reset-confirm"), payload)
    reused = csrf_post(client, reverse("password-reset-confirm"), payload)
    assert completed.status_code == 200
    assert reused.status_code == 400

    client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")
    old_access = client.get(reverse("accounts:me"))
    assert old_access.status_code == 401
    client.cookies["sfms_refresh"] = old_refresh
    old_refresh_response = csrf_post(client, reverse("token_refresh"), {})
    assert old_refresh_response.status_code == 401


@pytest.mark.django_db
@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
def test_expired_password_reset_token_is_rejected(auth_user):
    from django.test import TestCase

    with TestCase.captureOnCommitCallbacks(execute=True):
        csrf_post(APIClient(), reverse("password-reset"), {"email": auth_user.email})
    query = parse_qs(urlparse(mail.outbox[-1].body.splitlines()[2]).fragment)
    from django.utils import timezone

    from apps.accounts.models import AuthActionToken

    record = AuthActionToken.objects.get(token_hash=hash_token(query["token"][0]))
    record.expires_at = timezone.now() - timedelta(seconds=1)
    record.save(update_fields=["expires_at"])
    response = csrf_post(
        APIClient(),
        reverse("password-reset-confirm"),
        {
            "uid": query["uid"][0],
            "token": query["token"][0],
            "password": "ACompletelyNew!Password2046",
        },
    )
    assert response.status_code == 400
    assert response.data["code"] == "invalid_reset_token"


@pytest.mark.django_db
def test_authenticated_password_change_requires_current_password(auth_user):
    client = APIClient()
    login = csrf_post(
        client,
        reverse("auth-login"),
        {"email": auth_user.email, "password": PASSWORD},
    )
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")
    response = csrf_post(
        client,
        reverse("password-change"),
        {
            "current_password": PASSWORD,
            "new_password": "ACompletelyNew!Password2046",
        },
    )
    assert response.status_code == 200
    auth_user.refresh_from_db()
    assert auth_user.check_password("ACompletelyNew!Password2046")


@pytest.mark.django_db
def test_school_selection_checks_active_membership(auth_user):
    school_a = School.objects.create(
        name="Auth School A",
        code="AUTH-A",
        email="a@example.test",
        status=SchoolStatus.ACTIVE,
    )
    school_b = School.objects.create(
        name="Auth School B",
        code="AUTH-B",
        email="b@example.test",
        status=SchoolStatus.ACTIVE,
    )
    SchoolMembership.objects.create(
        user=auth_user, school=school_a, role=SchoolRole.FINANCE_ASSISTANT
    )
    client = APIClient()
    client.force_authenticate(auth_user)

    allowed = client.post(
        reverse("accounts:select-school"),
        {"school_id": str(school_a.id)},
        format="json",
    )
    denied = client.post(
        reverse("accounts:select-school"),
        {"school_id": str(school_b.id)},
        format="json",
    )

    assert allowed.status_code == 200
    assert allowed.data["memberships"][0]["school_id"] == str(school_a.id)
    assert denied.status_code == 403


@pytest.mark.django_db
def test_user_can_switch_between_active_school_memberships(auth_user):
    school_a = School.objects.create(
        name="Switch School A",
        code="SWITCH-A",
        email="switch-a@example.test",
        status=SchoolStatus.ACTIVE,
    )
    school_b = School.objects.create(
        name="Switch School B",
        code="SWITCH-B",
        email="switch-b@example.test",
        status=SchoolStatus.ACTIVE,
    )
    SchoolMembership.objects.create(user=auth_user, school=school_a, role=SchoolRole.FINANCE_ASSISTANT)
    SchoolMembership.objects.create(user=auth_user, school=school_b, role=SchoolRole.FINANCE_ASSISTANT)
    client = APIClient()
    client.force_authenticate(auth_user)

    first = client.post(
        reverse("accounts:select-school"),
        {"school_id": str(school_a.id)},
        format="json",
    )
    second = client.post(
        reverse("accounts:select-school"),
        {"school_id": str(school_b.id)},
        format="json",
    )

    assert first.status_code == 200
    assert second.status_code == 200
    assert {m["school_id"] for m in second.data["memberships"]} == {
        str(school_a.id),
        str(school_b.id),
    }


@pytest.mark.django_db
def test_inactive_school_membership_cannot_be_selected(auth_user):
    school = School.objects.create(
        name="Inactive Switch School",
        code="INACTIVE-SWITCH",
        email="inactive-switch@example.test",
        status=SchoolStatus.ACTIVE,
    )
    SchoolMembership.objects.create(
        user=auth_user,
        school=school,
        role=SchoolRole.FINANCE_ASSISTANT,
        is_active=False,
    )
    client = APIClient()
    client.force_authenticate(auth_user)

    response = client.post(
        reverse("accounts:select-school"),
        {"school_id": str(school.id)},
        format="json",
    )

    assert response.status_code == 403


@pytest.mark.django_db
@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
def test_school_admin_invites_an_inactive_account_for_activation():
    school = School.objects.create(
        name="Invitation School",
        code="INVITE-SCHOOL",
        email="invite-school@example.test",
        status=SchoolStatus.ACTIVE,
    )
    admin = User.objects.create_user(
        email="school-admin@example.test",
        password=PASSWORD,
        full_name="School Admin",
    )
    SchoolMembership.objects.create(
        user=admin, school=school, role=SchoolRole.SCHOOL_ADMIN
    )
    client = APIClient()
    client.force_authenticate(admin)
    from django.test import TestCase

    with TestCase.captureOnCommitCallbacks(execute=True):
        response = client.post(
            reverse("schools:school-invitations"),
            {
                "email": "new-teacher@example.test",
                "full_name": "New Teacher",
                "role": SchoolRole.FINANCE_ASSISTANT,
            },
            format="json",
            HTTP_X_SCHOOL_ID=str(school.id),
        )

    assert response.status_code == 201
    invited = User.objects.get(email="new-teacher@example.test")
    assert not invited.is_active
    assert (
        SchoolMembership.objects.get(user=invited, school=school).role
        == SchoolRole.FINANCE_ASSISTANT
    )
    assert len(mail.outbox) == 1
    assert AuditLog.objects.filter(action="ACCOUNT_INVITED", actor=admin).exists()
    query = parse_qs(urlparse(mail.outbox[0].body.splitlines()[2]).fragment)
    activation = csrf_post(
        APIClient(),
        reverse("account-activate"),
        {
            "uid": query["uid"][0],
            "token": query["token"][0],
            "password": "NewTeacherSecure!2046",
        },
    )
    invited.refresh_from_db()
    assert activation.status_code == 200
    assert invited.is_active
    assert invited.check_password("NewTeacherSecure!2046")


@pytest.mark.django_db
def test_teacher_cannot_invite_or_assign_privileged_role():
    school = School.objects.create(
        name="Invite Denial School",
        code="INVITE-DENIAL",
        email="invite-denial@example.test",
        status=SchoolStatus.ACTIVE,
    )
    assistant = User.objects.create_user(
        email="assistant-denial@example.test",
        password=PASSWORD,
        full_name="Finance Assistant",
    )
    SchoolMembership.objects.create(
        user=assistant, school=school, role=SchoolRole.FINANCE_ASSISTANT
    )
    client = APIClient()
    client.force_authenticate(assistant)
    response = client.post(
        reverse("schools:school-invitations"),
        {
            "email": "principal-target@example.test",
            "full_name": "Principal Target",
            "role": SchoolRole.PRINCIPAL,
        },
        format="json",
        HTTP_X_SCHOOL_ID=str(school.id),
    )

    assert response.status_code == 403
    assert not User.objects.filter(email="principal-target@example.test").exists()


@pytest.mark.django_db
@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
def test_platform_onboarding_creates_school_admin_invitation():
    platform_admin = User.objects.create_superuser(
        email="platform-onboard@example.test",
        password=PASSWORD,
        full_name="Platform Onboarding Admin",
    )
    client = APIClient()
    client.force_authenticate(platform_admin)
    from django.test import TestCase

    with TestCase.captureOnCommitCallbacks(execute=True):
        response = client.post(
            reverse("schools:onboard-school"),
            {
                "school": {
                    "name": "Onboarded School",
                    "code": "ONBOARD-001",
                    "email": "school@example.test",
                },
                "administrator_email": "initial-admin@example.test",
                "administrator_full_name": "Initial School Admin",
            },
            format="json",
        )

    assert response.status_code == 201, response.data
    school = School.objects.get(code="ONBOARD-001")
    admin = User.objects.get(email="initial-admin@example.test")
    assert not admin.is_active
    membership = SchoolMembership.objects.get(user=admin, school=school)
    assert membership.role == SchoolRole.SCHOOL_ADMIN
    assert membership.is_default
    assert len(mail.outbox) == 1
