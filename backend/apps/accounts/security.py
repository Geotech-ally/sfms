"""Security primitives for SFMS authentication.

Covers purpose-bound action tokens (password reset / account activation),
scoped short-lived tokens used during the MFA login challenge, TOTP
verification with replay protection, hashed recovery codes, and the
privileged-role MFA policy. Raw tokens and TOTP secrets are never stored
in plaintext: tokens are stored as SHA-256 hashes (plus a short-lived
Fernet-encrypted copy needed to build the email link), TOTP secrets are
Fernet-encrypted, and recovery codes are stored as Django password hashes.
"""

import base64
import hashlib
import hmac
import json
import secrets
import time
from datetime import timedelta

import pyotp
from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.contrib.auth.hashers import check_password as hash_check_password
from django.contrib.auth.hashers import make_password
from django.core import signing
from django.db.models import Q
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from apps.accounts.models import (
    AuthActionToken,
    AuthActionTokenPurpose,
    MFARecoveryCode,
    UserMFA,
)

PRIVILEGED_SCHOOL_ROLES = frozenset({"PRINCIPAL", "BURSAR", "ACCOUNTANT"})
MFA_ISSUER = "SFMS"
RECOVERY_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
RECOVERY_CODE_COUNT = 10


def _fernet() -> Fernet:
    key = getattr(settings, "AUTH_MFA_ENCRYPTION_KEY", "") or ""
    if not key:
        derived = hashlib.sha256(
            f"{settings.SECRET_KEY}::sfms-auth-encryption".encode()
        ).digest()
        key = base64.urlsafe_b64encode(derived).decode()
    return Fernet(key.encode() if isinstance(key, str) else key)


def encrypt_secret(plaintext: str) -> str:
    return _fernet().encrypt(plaintext.encode()).decode()


def decrypt_secret(ciphertext: str) -> str:
    try:
        return _fernet().decrypt(ciphertext.encode()).decode()
    except InvalidToken:
        return ""


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode()).hexdigest()


def hash_email(email: str) -> str:
    return hashlib.sha256(email.strip().casefold().encode()).hexdigest()


def action_link(user, raw_token: str, purpose: str) -> str:
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    path = (
        "/activate"
        if purpose == AuthActionTokenPurpose.ACCOUNT_ACTIVATION
        else "/reset-password"
    )
    return f"{settings.AUTH_FRONTEND_BASE_URL.rstrip('/')}{path}#uid={uid}&token={raw_token}"


def create_action_token(user, purpose: str) -> tuple[AuthActionToken, str]:
    """Create a fresh token for ``purpose``, superseding prior live ones."""
    AuthActionToken.objects.filter(
        user=user, purpose=purpose, consumed_at__isnull=True
    ).update(consumed_at=timezone.now(), encrypted_token="")
    raw_token = secrets.token_urlsafe(32)
    hours = (
        settings.AUTH_ACTIVATION_TOKEN_HOURS
        if purpose == AuthActionTokenPurpose.ACCOUNT_ACTIVATION
        else settings.AUTH_PASSWORD_RESET_TOKEN_HOURS
    )
    record = AuthActionToken.objects.create(
        user=user,
        purpose=purpose,
        token_hash=hash_token(raw_token),
        encrypted_token=encrypt_secret(raw_token),
        expires_at=timezone.now() + timedelta(hours=hours),
    )
    return record, raw_token


def valid_action_token(user, purpose: str, raw_token: str) -> AuthActionToken | None:
    if not user or not raw_token:
        return None
    record = (
        AuthActionToken.objects.filter(
            user=user,
            purpose=purpose,
            token_hash=hash_token(raw_token),
            consumed_at__isnull=True,
        )
        .select_for_update()
        .first()
    )
    if record is None or record.expires_at <= timezone.now():
        return None
    return record


def consume_action_token(record: AuthActionToken) -> None:
    record.consumed_at = timezone.now()
    record.encrypted_token = ""
    record.save(update_fields=["consumed_at", "encrypted_token"])


def make_scoped_token(user, purpose: str) -> str:
    minutes = getattr(settings, "AUTH_MFA_CHALLENGE_MINUTES", 10)
    payload = json.dumps(
        {
            "user_id": str(user.pk),
            "purpose": purpose,
            "exp": int(time.time()) + minutes * 60,
        }
    )
    return signing.dumps(payload, salt=f"sfms.{purpose}")


def read_scoped_token(token: str, purpose: str) -> str | None:
    """Return the user id bound to a scoped token, or None if invalid."""
    if not token:
        return None
    try:
        payload = signing.loads(token, salt=f"sfms.{purpose}")
        data = json.loads(payload)
    except (signing.BadSignature, ValueError, TypeError):
        return None
    if data.get("purpose") != purpose or int(data.get("exp", 0)) < int(time.time()):
        return None
    return data.get("user_id")


def get_user_mfa(user) -> UserMFA | None:
    return UserMFA.objects.filter(user=user).first()


def user_mfa_enabled(user) -> bool:
    mfa = get_user_mfa(user)
    return bool(mfa and mfa.is_enabled)


def user_requires_mfa(user) -> bool:
    """Privileged roles must complete MFA: Principal, Bursar, Accountant,
    and any holder of a platform role assignment."""
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    from apps.rbac.models import get_platform_permission_codes

    if get_platform_permission_codes(user):
        return True
    return user.school_memberships.filter(
        is_active=True,
        school__status__in=["ACTIVE", "ONBOARDING"],
    ).filter(
        Q(
            role__in=PRIVILEGED_SCHOOL_ROLES,
            role_definition__is_active=True,
        )
        | Q(
            additional_role_assignments__revoked_at__isnull=True,
            additional_role_assignments__role_definition__code__in=PRIVILEGED_SCHOOL_ROLES,
            additional_role_assignments__role_definition__is_active=True,
        )
    ).exists()


def _matching_totp_step(secret: str, code: str, now_ts: int | None = None) -> int | None:
    cleaned = code.replace(" ", "").strip()
    if not cleaned.isdigit():
        return None
    totp = pyotp.TOTP(secret)
    current = int((now_ts or time.time()) // 30)
    for step in (current - 1, current, current + 1):
        expected = totp.at(step * 30)
        if hmac.compare_digest(expected, cleaned.zfill(6)):
            return step
    return None


def verify_totp_code(user_mfa: UserMFA, code: str, *, pending: bool = False) -> bool:
    """Verify a TOTP code with replay protection via ``last_used_step``."""
    encrypted = (
        user_mfa.pending_secret_encrypted if pending else user_mfa.secret_encrypted
    )
    if not encrypted:
        return False
    secret = decrypt_secret(encrypted)
    if not secret:
        return False
    step = _matching_totp_step(secret, code)
    if step is None:
        return False
    if not pending and user_mfa.last_used_step is not None and step <= user_mfa.last_used_step:
        return False
    user_mfa.last_used_step = step
    user_mfa.save(update_fields=["last_used_step", "updated_at"])
    return True


def generate_recovery_codes(user) -> list[str]:
    """Replace all recovery codes; return plaintext codes exactly once."""
    MFARecoveryCode.objects.filter(user=user).delete()
    codes = []
    for _ in range(RECOVERY_CODE_COUNT):
        raw = "".join(secrets.choice(RECOVERY_CODE_ALPHABET) for _ in range(8))
        codes.append(f"{raw[:4]}-{raw[4:]}")
        MFARecoveryCode.objects.create(
            user=user, code_hash=make_password(normalize_recovery_code(codes[-1]))
        )
    return codes


def normalize_recovery_code(code: str) -> str:
    return "".join(ch for ch in (code or "").upper() if ch.isalnum())


def check_recovery_code(user, code: str) -> bool:
    """Constant-work-ish check; consumes the code on success."""
    normalized = normalize_recovery_code(code)
    if len(normalized) != 8:
        return False
    matched = None
    for record in MFARecoveryCode.objects.filter(
        user=user, consumed_at__isnull=True
    ):
        if hash_check_password(normalized, record.code_hash):
            matched = record
            break
    if matched is None:
        return False
    matched.consumed_at = timezone.now()
    matched.save(update_fields=["consumed_at"])
    return True


def clear_user_mfa(user) -> None:
    UserMFA.objects.filter(user=user).update(
        secret_encrypted="", pending_secret_encrypted="", enabled_at=None,
        last_used_step=None,
    )
    MFARecoveryCode.objects.filter(user=user).delete()


def new_totp_secret() -> str:
    return pyotp.random_base32()


def provisioning_uri(user, secret: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(
        name=user.email, issuer_name=MFA_ISSUER
    )
