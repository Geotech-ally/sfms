"""Authentication views.

Login (account lockout + MFA gate), cookie-based refresh with rotation,
logout, password reset, account activation, password change, per-session
management and TOTP MFA enrollment/verification/reset.

Password-reset and account-activation are strictly separated:
- reset tokens only work for already-active accounts and never change
  ``is_active`` — a reset can never reactivate a disabled account;
- activation tokens only work for accounts explicitly marked
  ``pending_activation`` (invited/onboarded) and are the only flow that
  activates an account.
Tokens are purpose-bound, single-use, hashed at rest (apps.accounts.security).
"""

import hashlib
import hmac
import ipaddress
import logging
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.http import Http404
from django.middleware.csrf import get_token
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.utils.http import urlsafe_base64_decode
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework import serializers, status
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import get_md5_hash_password
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.authentication import SessionJWTAuthentication
from apps.accounts.models import (
    AuthActionTokenPurpose,
    LoginAttempt,
    User,
    UserMFA,
    UserSession,
)
from apps.accounts.security import (
    check_recovery_code,
    clear_user_mfa,
    consume_action_token,
    create_action_token,
    encrypt_secret,
    generate_recovery_codes,
    get_user_mfa,
    hash_email,
    hash_token,
    make_scoped_token,
    new_totp_secret,
    provisioning_uri,
    read_scoped_token,
    user_mfa_enabled,
    user_requires_mfa,
    valid_action_token,
    verify_totp_code,
)
from apps.accounts.serializers import UserSessionSerializer
from apps.accounts.tasks import send_auth_action_email_task
from apps.audit.models import AuditLog
from apps.tenants.permissions import has_platform_permission

logger = logging.getLogger(__name__)

REFRESH_COOKIE_NAME = settings.AUTH_REFRESH_COOKIE_NAME
REFRESH_COOKIE_PATH = settings.AUTH_REFRESH_COOKIE_PATH
REFRESH_COOKIE_SECURE = settings.AUTH_REFRESH_COOKIE_SECURE
REFRESH_COOKIE_SAMESITE = settings.AUTH_REFRESH_COOKIE_SAMESITE
REFRESH_COOKIE_MAX_AGE = int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds())

INVALID_CREDENTIALS = {"code": "invalid_credentials", "detail": "Invalid email or password."}
SESSION_EXPIRED = {"code": "session_expired", "detail": "Session expired. Sign in again."}


def _client_ip(request):
    value = request.META.get("REMOTE_ADDR")
    try:
        return str(ipaddress.ip_address(value)) if value else None
    except ValueError:
        return None


def _record_auth_event(request, action, user=None, metadata=None):
    AuditLog.objects.create(
        actor=user,
        action=action,
        resource_type="Auth",
        resource_id=str(user.pk) if user else "unknown",
        ip_address=_client_ip(request),
        user_agent=(request.META.get("HTTP_USER_AGENT") or "")[:512],
        metadata=metadata or {},
    )


def _set_refresh_cookie(response, refresh_token):
    response.set_cookie(
        REFRESH_COOKIE_NAME,
        str(refresh_token),
        max_age=REFRESH_COOKIE_MAX_AGE,
        httponly=True,
        secure=REFRESH_COOKIE_SECURE,
        samesite=REFRESH_COOKIE_SAMESITE,
        path=REFRESH_COOKIE_PATH,
    )


def _delete_refresh_cookie(response):
    response.delete_cookie(
        REFRESH_COOKIE_NAME,
        path=REFRESH_COOKIE_PATH,
        samesite=REFRESH_COOKIE_SAMESITE,
    )


def _blacklist_refresh_token(raw_token):
    if not raw_token:
        return None
    try:
        token = RefreshToken(raw_token)
        user = User.objects.filter(
            pk=token.payload.get(api_settings.USER_ID_CLAIM)
        ).first()
        token.blacklist()
        return user
    except TokenError:
        return None


def _blacklist_user_refresh_tokens(user):
    from rest_framework_simplejwt.token_blacklist.models import (
        BlacklistedToken,
        OutstandingToken,
    )

    outstanding = OutstandingToken.objects.filter(
        user=user, blacklistedtoken__isnull=True
    )
    for token in outstanding.iterator():
        BlacklistedToken.objects.get_or_create(token=token)


def _revoke_all_sessions(user, keep_sid=None):
    qs = UserSession.objects.filter(user=user, revoked_at__isnull=True)
    if keep_sid:
        qs = qs.exclude(pk=keep_sid)
    qs.update(revoked_at=timezone.now())


def _queue_action_email(user, purpose, request=None):
    """Create a purpose-bound token; dispatch its email after commit."""
    record, _raw = create_action_token(user, purpose)

    def dispatch():
        try:
            send_auth_action_email_task.delay(str(record.id))
        except Exception:
            logger.exception("failed to enqueue auth action email")
            AuditLog.objects.create(
                actor=user,
                action="AUTH_ACTION_EMAIL_FAILED",
                resource_type="AuthActionToken",
                resource_id=str(record.id),
                metadata={"purpose": purpose, "error": "enqueue_failed"},
            )

    transaction.on_commit(dispatch)
    return record


def _send_account_action_email(user, *, activation=False, request=None):
    """Backwards-compatible helper for invitation/onboarding callers."""
    purpose = (
        AuthActionTokenPurpose.ACCOUNT_ACTIVATION
        if activation
        else AuthActionTokenPurpose.PASSWORD_RESET
    )
    return _queue_action_email(user, purpose, request)


def _issue_session_tokens(user, request):
    """Create a UserSession and issue tokens bound to it via ``sid``."""
    session = UserSession.objects.create(
        user=user,
        refresh_jti_hash="",
        ip_address=_client_ip(request),
        user_agent=(request.META.get("HTTP_USER_AGENT") or "")[:512],
        expires_at=timezone.now() + api_settings.REFRESH_TOKEN_LIFETIME,
    )
    refresh = RefreshToken.for_user(user)
    refresh["sid"] = str(session.id)
    session.refresh_jti_hash = hashlib.sha256(refresh["jti"].encode()).hexdigest()
    session.save(update_fields=["refresh_jti_hash"])
    access = refresh.access_token
    access["sid"] = str(session.id)
    return str(access), refresh, session


def _peek_refresh_payload(raw_token):
    """Best-effort unverified payload read (replay/revocation paths only)."""
    try:
        import jwt as pyjwt

        return pyjwt.decode(raw_token, options={"verify_signature": False})
    except Exception:
        return {}


class LoginInputSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(trim_whitespace=False, write_only=True)


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordActionSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()
    password = serializers.CharField(trim_whitespace=False, write_only=True)


class PasswordChangeSerializer(serializers.Serializer):
    current_password = serializers.CharField(trim_whitespace=False, write_only=True)
    new_password = serializers.CharField(trim_whitespace=False, write_only=True)


class MFAVerifySerializer(serializers.Serializer):
    code = serializers.CharField(max_length=64, trim_whitespace=True)


class RevokeAllSessionsSerializer(serializers.Serializer):
    keep_current = serializers.BooleanField(required=False, default=False)


class AuthCsrfView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = []

    @method_decorator(ensure_csrf_cookie)
    def get(self, request):
        return Response({"csrfToken": get_token(request)})


class AuthLoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    @method_decorator(csrf_protect)
    def post(self, request):
        input_serializer = LoginInputSerializer(data=request.data)
        input_serializer.is_valid(raise_exception=True)
        email = input_serializer.validated_data["email"].strip()
        password = input_serializer.validated_data["password"]
        candidate = User.objects.filter(email__iexact=email).first()
        now = timezone.now()

        # Locked accounts get the generic response even with the correct
        # password; lock state is never disclosed to the client.
        if candidate is not None and candidate.locked_until and candidate.locked_until > now:
            LoginAttempt.objects.create(
                user=candidate,
                email_hash=hash_email(email),
                ip_address=_client_ip(request),
                successful=False,
            )
            _record_auth_event(request, "AUTH_LOGIN_FAILED", user=candidate)
            return Response(INVALID_CREDENTIALS, status=status.HTTP_401_UNAUTHORIZED)

        authenticated_user = (
            candidate if candidate and candidate.check_password(password) else None
        )
        if authenticated_user is None:
            self._record_failed_login(request, candidate, email)
            return Response(INVALID_CREDENTIALS, status=status.HTTP_401_UNAUTHORIZED)

        if not authenticated_user.is_active and not authenticated_user.pending_activation:
            LoginAttempt.objects.create(
                user=authenticated_user,
                email_hash=hash_email(email),
                ip_address=_client_ip(request),
                successful=False,
            )
            _record_auth_event(request, "AUTH_LOGIN_FAILED", user=authenticated_user)
            return Response(
                {
                    "code": "account_disabled",
                    "detail": "This account is disabled. Contact your school administrator.",
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        if not authenticated_user.is_active:
            LoginAttempt.objects.create(
                user=authenticated_user,
                email_hash=hash_email(email),
                ip_address=_client_ip(request),
                successful=False,
            )
            _record_auth_event(
                request, "AUTH_LOGIN_PENDING_ACTIVATION", user=authenticated_user
            )
            return Response(
                {
                    "code": "account_pending_activation",
                    "detail": "This account has not been activated yet. Use the activation link sent to your email.",
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        LoginAttempt.objects.create(
            user=authenticated_user,
            email_hash=hash_email(email),
            ip_address=_client_ip(request),
            successful=True,
        )
        if authenticated_user.locked_until:
            authenticated_user.locked_until = None
            authenticated_user.save(update_fields=["locked_until"])

        # MFA gate for privileged roles: no session tokens are issued until
        # the second factor (or enrollment) completes.
        if user_requires_mfa(authenticated_user):
            if user_mfa_enabled(authenticated_user):
                _record_auth_event(
                    request, "AUTH_MFA_CHALLENGE_ISSUED", user=authenticated_user
                )
                return Response(
                    {
                        "mfa_required": True,
                        "mfa_token": make_scoped_token(authenticated_user, "mfa_verify"),
                    }
                )
            _record_auth_event(
                request, "AUTH_MFA_ENROLLMENT_REQUIRED", user=authenticated_user
            )
            return Response(
                {
                    "mfa_enrollment_required": True,
                    "mfa_token": make_scoped_token(authenticated_user, "mfa_enroll"),
                }
            )

        _record_auth_event(request, "AUTH_LOGIN_SUCCEEDED", user=authenticated_user)
        access, refresh, _session = _issue_session_tokens(authenticated_user, request)
        response = Response({"access": access})
        _set_refresh_cookie(response, refresh)
        return response

    def _record_failed_login(self, request, candidate, email):
        LoginAttempt.objects.create(
            user=candidate,
            email_hash=hash_email(email),
            ip_address=_client_ip(request),
            successful=False,
        )
        _record_auth_event(
            request,
            "AUTH_LOGIN_FAILED",
            user=candidate if candidate and candidate.check_password(
                (LoginInputSerializer(data=request.data).initial_data or {}).get("password", "")
            ) else None,
        )
        if candidate is None:
            return
        now = timezone.now()
        window_start = now - timedelta(minutes=settings.LOGIN_FAILURE_WINDOW_MINUTES)
        last_success = (
            LoginAttempt.objects.filter(user=candidate, successful=True)
            .order_by("-created_at")
            .values_list("created_at", flat=True)
            .first()
        )
        failures_qs = LoginAttempt.objects.filter(
            user=candidate, successful=False, created_at__gte=window_start
        )
        if last_success is not None:
            failures_qs = failures_qs.filter(created_at__gt=last_success)
        if failures_qs.count() >= settings.LOGIN_MAX_FAILURES and (
            not candidate.locked_until or candidate.locked_until <= now
        ):
            candidate.locked_until = now + timedelta(minutes=settings.LOGIN_LOCKOUT_MINUTES)
            candidate.save(update_fields=["locked_until"])
            _record_auth_event(request, "AUTH_ACCOUNT_LOCKED", user=candidate)


class AuthTokenRefreshView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "token_refresh"

    @method_decorator(csrf_protect)
    def post(self, request):
        raw_token = request.COOKIES.get(REFRESH_COOKIE_NAME)
        if not raw_token:
            return self._expired_response()
        try:
            refresh = RefreshToken(raw_token)
        except TokenError:
            self._revoke_session_on_replay(raw_token)
            return self._expired_response()

        sid = refresh.get("sid")
        if sid:
            return self._refresh_session(refresh, sid)
        return self._refresh_legacy(refresh)

    @staticmethod
    def _expired_response():
        response = Response(SESSION_EXPIRED, status=status.HTTP_401_UNAUTHORIZED)
        _delete_refresh_cookie(response)
        return response

    @staticmethod
    def _revoke_session_on_replay(raw_token):
        sid = _peek_refresh_payload(raw_token).get("sid")
        if not sid:
            return
        # A blacklisted/rotated refresh token was replayed: treat as
        # possible theft and revoke the whole session.
        UserSession.objects.filter(pk=sid, revoked_at__isnull=True).update(
            revoked_at=timezone.now()
        )

    def _refresh_session(self, refresh, sid):
        now = timezone.now()
        session = (
            UserSession.objects.select_related("user")
            .filter(pk=sid, revoked_at__isnull=True, expires_at__gt=now)
            .first()
        )
        if session is None:
            return self._expired_response()
        user = session.user
        if not user.is_active or not hmac.compare_digest(
            session.refresh_jti_hash, hash_token(refresh["jti"])
        ):
            return self._expired_response()
        if api_settings.CHECK_REVOKE_TOKEN and refresh.get(
            api_settings.REVOKE_TOKEN_CLAIM
        ) != get_md5_hash_password(user.password):
            return self._expired_response()
        try:
            refresh.blacklist()
        except TokenError:
            pass
        new_refresh = RefreshToken.for_user(user)
        new_refresh["sid"] = sid
        session.refresh_jti_hash = hash_token(new_refresh["jti"])
        session.last_seen_at = now
        session.save(update_fields=["refresh_jti_hash", "last_seen_at"])
        access = new_refresh.access_token
        access["sid"] = sid
        response = Response({"access": str(access)})
        _set_refresh_cookie(response, new_refresh)
        return response

    def _refresh_legacy(self, refresh):
        # Pre-session tokens (no sid): original rotation behaviour.
        try:
            user_id = refresh.payload.get(api_settings.USER_ID_CLAIM)
            user = User.objects.get(
                **{api_settings.USER_ID_FIELD: user_id}, is_active=True
            )
            if api_settings.CHECK_REVOKE_TOKEN and refresh.get(
                api_settings.REVOKE_TOKEN_CLAIM
            ) != get_md5_hash_password(user.password):
                raise AuthenticationFailed("Session expired.")
            serializer = TokenRefreshSerializer(data={"refresh": str(refresh)})
            serializer.is_valid(raise_exception=True)
        except (User.DoesNotExist, TokenError, AuthenticationFailed, serializers.ValidationError):
            return self._expired_response()
        response = Response({"access": serializer.validated_data["access"]})
        rotated = serializer.validated_data.get("refresh")
        if rotated:
            _set_refresh_cookie(response, rotated)
        return response


class AuthLogoutView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    @method_decorator(csrf_protect)
    def post(self, request):
        raw_token = request.COOKIES.get(REFRESH_COOKIE_NAME)
        sid = _peek_refresh_payload(raw_token).get("sid") if raw_token else None
        if sid:
            UserSession.objects.filter(pk=sid, revoked_at__isnull=True).update(
                revoked_at=timezone.now()
            )
        user = _blacklist_refresh_token(raw_token)
        if user:
            _record_auth_event(request, "AUTH_LOGOUT", user)
        response = Response(status=status.HTTP_204_NO_CONTENT)
        _delete_refresh_cookie(response)
        return response


class PasswordResetRequestView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_reset"

    @method_decorator(csrf_protect)
    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = User.objects.filter(
            email__iexact=serializer.validated_data["email"].strip(),
            is_active=True,
            pending_activation=False,
        ).first()
        if user:
            _queue_action_email(user, AuthActionTokenPurpose.PASSWORD_RESET, request)
            _record_auth_event(request, "AUTH_PASSWORD_RESET_REQUESTED", user)
        return Response(
            {
                "detail": "If an active account matches that email, reset instructions have been sent."
            },
            status=status.HTTP_202_ACCEPTED,
        )


class _PasswordActionConfirmView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_reset"
    purpose = None
    invalid_code = "invalid_action_token"
    event_action = "AUTH_PASSWORD_ACTION_COMPLETED"
    success_detail = "Password updated."

    @staticmethod
    def _get_user(uid):
        try:
            user_id = urlsafe_base64_decode(uid).decode()
            return User.objects.filter(pk=user_id).first()
        except (TypeError, ValueError, UnicodeDecodeError):
            return None

    def _purpose_allowed(self, user) -> bool:
        raise NotImplementedError

    @method_decorator(csrf_protect)
    @transaction.atomic
    def post(self, request):
        serializer = PasswordActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = self._get_user(serializer.validated_data["uid"])
        record = valid_action_token(
            user, self.purpose, serializer.validated_data["token"]
        )
        if record is None or not self._purpose_allowed(user):
            return Response(
                {"code": self.invalid_code, "detail": "This link is invalid or has expired."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        password = serializer.validated_data["password"]
        try:
            password_validation.validate_password(password, user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": list(exc.messages)}) from exc

        user.set_password(password)
        if self.purpose == AuthActionTokenPurpose.ACCOUNT_ACTIVATION:
            user.is_active = True
            user.pending_activation = False
            user.save(update_fields=["password", "is_active", "pending_activation"])
        else:
            # Password reset never reactivates an account and never clears
            # a pending-activation state.
            user.save(update_fields=["password"])
        consume_action_token(record)
        _blacklist_user_refresh_tokens(user)
        _revoke_all_sessions(user)
        _record_auth_event(request, self.event_action, user)
        return Response({"detail": self.success_detail})


class PasswordResetConfirmView(_PasswordActionConfirmView):
    purpose = AuthActionTokenPurpose.PASSWORD_RESET
    invalid_code = "invalid_reset_token"
    event_action = "AUTH_PASSWORD_RESET_COMPLETED"
    success_detail = "Password updated. You can now sign in."

    def _purpose_allowed(self, user) -> bool:
        # Reset is only for already-active accounts. It must never
        # reactivate an administrator-disabled account.
        return bool(user and user.is_active and not user.pending_activation)


class AccountActivationView(_PasswordActionConfirmView):
    purpose = AuthActionTokenPurpose.ACCOUNT_ACTIVATION
    invalid_code = "invalid_activation_token"
    event_action = "AUTH_ACCOUNT_ACTIVATED"
    success_detail = "Account activated. You can now sign in."

    def _purpose_allowed(self, user) -> bool:
        # Only accounts created as pending invitations can be activated.
        return bool(user and user.pending_activation and not user.is_active)


class PasswordChangeView(APIView):
    permission_classes = [IsAuthenticated]

    @method_decorator(csrf_protect)
    @transaction.atomic
    def post(self, request):
        serializer = PasswordChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = request.user
        if not user.check_password(serializer.validated_data["current_password"]):
            raise serializers.ValidationError(
                {"current_password": "Current password is incorrect."}
            )

        password = serializer.validated_data["new_password"]
        try:
            password_validation.validate_password(password, user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"new_password": list(exc.messages)}) from exc

        user.set_password(password)
        user.save(update_fields=["password"])
        _blacklist_user_refresh_tokens(user)
        _blacklist_refresh_token(request.COOKIES.get(REFRESH_COOKIE_NAME))
        _revoke_all_sessions(user)
        _record_auth_event(request, "AUTH_PASSWORD_CHANGED", user)
        response = Response({"detail": "Password changed. Sign in again."})
        _delete_refresh_cookie(response)
        return response


AuthPasswordChangeView = PasswordChangeView


class SessionListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        now = timezone.now()
        sessions = UserSession.objects.filter(
            user=request.user, revoked_at__isnull=True, expires_at__gt=now
        )
        serializer = UserSessionSerializer(sessions, many=True, context={"request": request})
        return Response(serializer.data)


class SessionRevokeView(APIView):
    permission_classes = [IsAuthenticated]

    @method_decorator(csrf_protect)
    def delete(self, request, pk):
        session = UserSession.objects.filter(
            user=request.user, pk=pk, revoked_at__isnull=True
        ).first()
        if session is None:
            raise Http404
        session.revoked_at = timezone.now()
        session.save(update_fields=["revoked_at"])
        _record_auth_event(
            request,
            "AUTH_SESSION_REVOKED",
            user=request.user,
            metadata={"session_id": str(session.id)},
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class RevokeAllSessionsView(APIView):
    permission_classes = [IsAuthenticated]

    @method_decorator(csrf_protect)
    def post(self, request):
        serializer = RevokeAllSessionsSerializer(data=request.data or {})
        serializer.is_valid(raise_exception=True)
        current_sid = None
        auth = getattr(request, "auth", None) or {}
        if hasattr(auth, "get"):
            current_sid = auth.get("sid")
        keep_current = bool(serializer.validated_data.get("keep_current")) and bool(current_sid)
        _revoke_all_sessions(
            request.user, keep_sid=current_sid if keep_current else None
        )
        _record_auth_event(request, "AUTH_ALL_SESSIONS_REVOKED", user=request.user)
        response = Response(status=status.HTTP_204_NO_CONTENT)
        if not keep_current:
            _delete_refresh_cookie(response)
        return response


class _MFAActorView(APIView):
    """Resolve the acting user from a full JWT session or a scoped token."""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "mfa"
    scoped_purpose = None

    def get_actor(self):
        request = self.request
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            authenticator = SessionJWTAuthentication()
            try:
                result = authenticator.authenticate(request)
            except AuthenticationFailed:
                result = None
            if result is not None:
                user, _validated = result
                return user
        if self.scoped_purpose:
            token = request.headers.get("X-MFA-Token") or request.data.get("mfa_token")
            user_id = read_scoped_token(token, self.scoped_purpose) if token else None
            if user_id:
                return User.objects.filter(pk=user_id, is_active=True).first()
        return None

    def actor_required(self):
        user = self.get_actor()
        if user is None:
            raise AuthenticationFailed(
                "A valid session or MFA token is required.", code="mfa_auth_required"
            )
        return user


class MFAEnrollStartView(_MFAActorView):
    scoped_purpose = "mfa_enroll"

    @method_decorator(csrf_protect)
    def post(self, request):
        user = self.actor_required()
        secret = new_totp_secret()
        mfa, _created = UserMFA.objects.get_or_create(user=user)
        mfa.pending_secret_encrypted = encrypt_secret(secret)
        mfa.save(update_fields=["pending_secret_encrypted", "updated_at"])
        _record_auth_event(request, "AUTH_MFA_ENROLLMENT_STARTED", user=user)
        return Response(
            {
                "otpauth_uri": provisioning_uri(user, secret),
                "secret": secret,
                "issuer": "SFMS",
            }
        )


class MFAEnrollConfirmView(_MFAActorView):
    scoped_purpose = "mfa_enroll"

    @method_decorator(csrf_protect)
    def post(self, request):
        user = self.actor_required()
        serializer = MFAVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        mfa = get_user_mfa(user)
        if mfa is None or not mfa.pending_secret_encrypted:
            return Response(
                {"code": "mfa_not_enrolling", "detail": "Start enrollment first."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not verify_totp_code(mfa, serializer.validated_data["code"], pending=True):
            _record_auth_event(request, "AUTH_MFA_ENROLLMENT_FAILED", user=user)
            return Response(
                {"code": "invalid_mfa_code", "detail": "Invalid authenticator code."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        mfa.secret_encrypted = mfa.pending_secret_encrypted
        mfa.pending_secret_encrypted = ""
        mfa.enabled_at = timezone.now()
        mfa.save(
            update_fields=[
                "secret_encrypted",
                "pending_secret_encrypted",
                "enabled_at",
                "updated_at",
            ]
        )
        codes = generate_recovery_codes(user)
        _record_auth_event(request, "AUTH_MFA_ENROLLMENT_COMPLETED", user=user)
        # Enrollment completes the login challenge for privileged users.
        access, refresh, _session = _issue_session_tokens(user, request)
        response = Response(
            {"access": access, "recovery_codes": codes, "mfa_enabled": True}
        )
        _set_refresh_cookie(response, refresh)
        return response


class MFAVerifyView(_MFAActorView):
    scoped_purpose = "mfa_verify"

    @method_decorator(csrf_protect)
    def post(self, request):
        user = self.actor_required()
        serializer = MFAVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        code = serializer.validated_data["code"]
        mfa = get_user_mfa(user)
        used_recovery = False
        verified = bool(mfa and mfa.is_enabled and verify_totp_code(mfa, code))
        if not verified and check_recovery_code(user, code):
            verified = True
            used_recovery = True
        if not verified:
            _record_auth_event(request, "AUTH_MFA_VERIFICATION_FAILED", user=user)
            return Response(
                {"code": "invalid_mfa_code", "detail": "Invalid code."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        _record_auth_event(
            request,
            "AUTH_MFA_RECOVERY_CODE_USED" if used_recovery else "AUTH_MFA_VERIFIED",
            user=user,
        )
        _record_auth_event(request, "AUTH_LOGIN_SUCCEEDED", user=user)
        access, refresh, _session = _issue_session_tokens(user, request)
        response = Response({"access": access})
        _set_refresh_cookie(response, refresh)
        return response


class MFAStatusView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        mfa = get_user_mfa(request.user)
        return Response(
            {
                "mfa_enabled": bool(mfa and mfa.is_enabled),
                "mfa_required": user_requires_mfa(request.user),
                "enrolled_at": mfa.enabled_at if mfa else None,
            }
        )


class MFAResetView(_MFAActorView):
    """Self-service secure MFA reset: session + password + TOTP/recovery."""

    @method_decorator(csrf_protect)
    def post(self, request):
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            raise AuthenticationFailed(
                "A valid session is required.", code="mfa_auth_required"
            )
        user = self.actor_required()
        password = request.data.get("password") or ""
        code = request.data.get("code") or ""
        if not user.check_password(password):
            return Response(
                {"code": "invalid_current_password", "detail": "Password is incorrect."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        mfa = get_user_mfa(user)
        ok = bool(mfa and mfa.is_enabled and verify_totp_code(mfa, code))
        if not ok:
            ok = check_recovery_code(user, code)
        if not ok:
            return Response(
                {"code": "invalid_mfa_code", "detail": "Invalid authenticator or recovery code."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        clear_user_mfa(user)
        _record_auth_event(request, "AUTH_MFA_RESET", user=user)
        return Response({"mfa_enabled": False})


class MFAAdminResetView(APIView):
    authentication_classes = [SessionJWTAuthentication]
    permission_classes = [has_platform_permission("platform.support.manage")]

    @method_decorator(csrf_protect)
    def post(self, request):
        email = (request.data.get("email") or "").strip()
        target = User.objects.filter(email__iexact=email).first()
        if target is None:
            return Response(
                {"code": "user_not_found", "detail": "No user exists for that email."},
                status=status.HTTP_404_NOT_FOUND,
            )
        clear_user_mfa(target)
        _record_auth_event(
            request,
            "AUTH_MFA_RESET_BY_ADMIN",
            user=request.user,
            metadata={"target_user_id": str(target.id)},
        )
        return Response({"mfa_enabled": False})
