import ipaddress

from django.conf import settings
from django.contrib.auth import authenticate, password_validation
from django.contrib.auth.signals import user_logged_in
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.db import transaction
from django.middleware.csrf import get_token
from django.utils.decorators import method_decorator
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework import serializers, status
from rest_framework.exceptions import AuthenticationFailed, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.utils import get_md5_hash_password

from apps.accounts.models import User
from apps.audit.models import AuditLog
REFRESH_COOKIE_NAME = settings.AUTH_REFRESH_COOKIE_NAME
REFRESH_COOKIE_PATH = settings.AUTH_REFRESH_COOKIE_PATH
REFRESH_COOKIE_SECURE = settings.AUTH_REFRESH_COOKIE_SECURE
REFRESH_COOKIE_SAMESITE = settings.AUTH_REFRESH_COOKIE_SAMESITE
REFRESH_COOKIE_MAX_AGE = int(
    settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()
)


def _client_ip(request):
    value = request.META.get("REMOTE_ADDR")
    try:
        return str(ipaddress.ip_address(value)) if value else None
    except ValueError:
        return None


def _record_auth_event(request, action, user=None):
    AuditLog.objects.create(
        actor=user,
        action=action,
        resource_type="Auth",
        resource_id=str(user.pk) if user else "unknown",
        ip_address=_client_ip(request),
        user_agent=(request.META.get("HTTP_USER_AGENT") or "")[:512],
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


def _action_link(path, user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    return (
        f"{settings.AUTH_FRONTEND_BASE_URL.rstrip('/')}{path}#uid={uid}&token={token}"
    )


def _send_account_action_email(user, *, activation=False):
    link = _action_link("/activate" if activation else "/reset-password", user)
    action = "activate your SFMS account" if activation else "reset your SFMS password"
    send_mail(
        subject="Activate your SFMS account"
        if activation
        else "Reset your SFMS password",
        message=f"Use this link to {action}:\n\n{link}\n\nIf you did not request this, ignore this email.",
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=False,
    )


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
        login_email = candidate.email if candidate else email
        user = authenticate(request, email=login_email, password=password)

        if user is None:
            disabled_with_valid_password = bool(
                candidate
                and not candidate.is_active
                and candidate.check_password(password)
            )
            _record_auth_event(
                request,
                "AUTH_LOGIN_FAILED",
                candidate if disabled_with_valid_password else None,
            )
            if disabled_with_valid_password:
                return Response(
                    {
                        "code": "account_disabled",
                        "detail": "This account is disabled. Contact your school administrator.",
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )
            return Response(
                {"detail": "Invalid email or password."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        refresh = RefreshToken.for_user(user)
        response = Response({"access": str(refresh.access_token)})
        _set_refresh_cookie(response, refresh)
        user_logged_in.send(sender=user.__class__, request=request, user=user)
        _record_auth_event(request, "AUTH_LOGIN_SUCCEEDED", user)
        return response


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
            user_id = refresh.payload.get(api_settings.USER_ID_CLAIM)
            user = User.objects.get(
                **{api_settings.USER_ID_FIELD: user_id},
                is_active=True,
            )
            if api_settings.CHECK_REVOKE_TOKEN and refresh.get(
                api_settings.REVOKE_TOKEN_CLAIM
            ) != get_md5_hash_password(user.password):
                raise AuthenticationFailed("Session expired.")

            serializer = TokenRefreshSerializer(data={"refresh": raw_token})
            serializer.is_valid(raise_exception=True)
        except (
            User.DoesNotExist,
            TokenError,
            AuthenticationFailed,
            ValidationError,
        ):
            return self._expired_response()

        response = Response({"access": serializer.validated_data["access"]})
        rotated = serializer.validated_data.get("refresh")
        if rotated:
            _set_refresh_cookie(response, rotated)
        return response

    @staticmethod
    def _expired_response():
        response = Response(
            {"code": "session_expired", "detail": "Session expired. Sign in again."},
            status=status.HTTP_401_UNAUTHORIZED,
        )
        _delete_refresh_cookie(response)
        return response


class AuthLogoutView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    @method_decorator(csrf_protect)
    def post(self, request):
        user = _blacklist_refresh_token(request.COOKIES.get(REFRESH_COOKIE_NAME))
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
        ).first()
        if user:
            _send_account_action_email(user)
            _record_auth_event(request, "AUTH_PASSWORD_RESET_REQUESTED", user)
        return Response(
            {
                "detail": "If an active account matches that email, reset instructions have been sent."
            },
            status=status.HTTP_202_ACCEPTED,
        )


class PasswordResetConfirmView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_reset"
    event_action = "AUTH_PASSWORD_RESET_COMPLETED"

    @method_decorator(csrf_protect)
    @transaction.atomic
    def post(self, request):
        serializer = PasswordActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = self._get_user(serializer.validated_data["uid"])
        if user is None or not default_token_generator.check_token(
            user, serializer.validated_data["token"]
        ):
            return Response(
                {
                    "code": "invalid_reset_token",
                    "detail": "This password link is invalid or expired.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        password = serializer.validated_data["password"]
        try:
            password_validation.validate_password(password, user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": list(exc.messages)}) from exc

        user.set_password(password)
        user.is_active = True
        user.save(update_fields=["password", "is_active", "updated_at"])
        _blacklist_user_refresh_tokens(user)
        _record_auth_event(request, self.event_action, user)
        return Response(
            {
                "detail": (
                    "Account activated. You can now sign in."
                    if self.event_action == "AUTH_ACCOUNT_ACTIVATED"
                    else "Password updated. You can now sign in."
                )
            }
        )

    @staticmethod
    def _get_user(uid):
        from django.utils.http import urlsafe_base64_decode

        try:
            user_id = urlsafe_base64_decode(uid).decode()
            return User.objects.filter(pk=user_id).first()
        except (ValueError, TypeError, UnicodeDecodeError):
            return None


class AccountActivationView(PasswordResetConfirmView):
    event_action = "AUTH_ACCOUNT_ACTIVATED"


class PasswordChangeView(APIView):
    permission_classes = [IsAuthenticated]

    @method_decorator(csrf_protect)
    @transaction.atomic
    def post(self, request):
        serializer = PasswordChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = request.user
        if not user.check_password(serializer.validated_data["current_password"]):
            raise ValidationError(
                {"current_password": "Current password is incorrect."}
            )

        password = serializer.validated_data["new_password"]
        try:
            password_validation.validate_password(password, user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(
                {"new_password": list(exc.messages)}
            ) from exc

        user.set_password(password)
        user.save(update_fields=["password", "updated_at"])
        _blacklist_user_refresh_tokens(user)
        _blacklist_refresh_token(request.COOKIES.get(REFRESH_COOKIE_NAME))
        _record_auth_event(request, "AUTH_PASSWORD_CHANGED", user)
        response = Response({"detail": "Password changed. Sign in again."})
        _delete_refresh_cookie(response)
        return response
