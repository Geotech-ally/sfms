"""JWT authentication that also enforces server-side session state.

Access tokens issued at login carry a ``sid`` claim naming the UserSession
row created for that login. If the session has been revoked or expired,
authentication fails immediately instead of waiting for the access token's
natural expiry. Legacy tokens without ``sid`` (issued before server-side
sessions existed) fall back to SimpleJWT's password-change revocation
check and expire within minutes.
"""

from django.utils import timezone
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication

from apps.accounts.models import UserSession


class SessionJWTAuthentication(JWTAuthentication):
    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        sid = validated_token.get("sid")
        if sid:
            now = timezone.now()
            session = UserSession.objects.filter(
                pk=sid, user=user, revoked_at__isnull=True, expires_at__gt=now
            ).first()
            if session is None:
                raise AuthenticationFailed("Session has been revoked.")
            if (now - session.last_seen_at).total_seconds() > 60:
                UserSession.objects.filter(pk=session.pk).update(last_seen_at=now)
        return user
