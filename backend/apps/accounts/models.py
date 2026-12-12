import uuid

from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models


class UserManager(BaseUserManager):
    def create_user(self, email: str, password: str | None = None, **extra_fields):
        if not email:
            raise ValueError("Users must have an email address.")
        normalized_email = self.normalize_email(email)
        user = self.model(email=normalized_email, **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, email: str, password: str, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_platform_admin", True)
        extra_fields.setdefault("is_active", True)
        return self.create_user(email=email, password=password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    """Platform-wide user identity with UUID PK; school access is governed by SchoolMembership."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True, max_length=255)
    full_name = models.CharField(max_length=255)
    phone_number = models.CharField(max_length=20, blank=True, default="")
    is_platform_admin = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    # True only for accounts created by invitation/onboarding that have not
    # yet activated. Administrator-disabled accounts have this False, so an
    # activation token can never reactivate them.
    pending_activation = models.BooleanField(default=False)
    locked_until = models.DateTimeField(null=True, blank=True)
    is_staff = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    class Meta:
        db_table = "users"
        ordering = ["email"]

    def __str__(self) -> str:
        return self.email


class AuthActionTokenPurpose(models.TextChoices):
    PASSWORD_RESET = "PASSWORD_RESET", "Password reset"
    ACCOUNT_ACTIVATION = "ACCOUNT_ACTIVATION", "Account activation"


class AuthActionToken(models.Model):
    """Single-use, purpose-bound password-reset / activation token.

    Only a SHA-256 hash of the raw token is used for validation. The raw
    token is retained briefly as a Fernet-encrypted copy so the async email
    task can build the link; it is cleared after the email is sent, when the
    token is consumed, and when it is superseded.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="auth_action_tokens"
    )
    purpose = models.CharField(
        max_length=24, choices=AuthActionTokenPurpose.choices, db_index=True
    )
    token_hash = models.CharField(max_length=64, unique=True)
    encrypted_token = models.TextField(blank=True, default="")
    expires_at = models.DateTimeField(db_index=True)
    consumed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "account_auth_action_tokens"
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["user", "purpose", "consumed_at"],
                name="idx_action_token_user_purpose",
            )
        ]

    def __str__(self) -> str:
        return f"{self.purpose} token for {self.user_id}"


class LoginAttempt(models.Model):
    """Failed/successful login attempts used for account-aware lockout."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="login_attempts",
    )
    email_hash = models.CharField(max_length=64, db_index=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    successful = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "account_login_attempts"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"login attempt {self.email_hash[:8]} success={self.successful}"


class UserSession(models.Model):
    """Server-side record for one issued refresh-token session.

    Stores no usable credential: only the SHA-256 hash of the refresh
    token's ``jti`` claim. Revoking a row immediately invalidates both the
    refresh token and any access token carrying this session's ``sid``.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="sessions")
    refresh_jti_hash = models.CharField(max_length=64, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    last_seen_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(db_index=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=512, blank=True, default="")

    class Meta:
        db_table = "account_user_sessions"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "revoked_at"], name="idx_session_user_revoked")
        ]

    @property
    def is_active(self) -> bool:
        from django.utils import timezone

        return self.revoked_at is None and self.expires_at > timezone.now()

    def __str__(self) -> str:
        return f"session {self.id} for {self.user_id}"


class UserMFA(models.Model):
    """TOTP enrollment for one user. Secrets are stored Fernet-encrypted."""

    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name="mfa"
    )
    secret_encrypted = models.TextField(blank=True, default="")
    pending_secret_encrypted = models.TextField(blank=True, default="")
    enabled_at = models.DateTimeField(null=True, blank=True)
    last_used_step = models.BigIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "account_user_mfa"

    @property
    def is_enabled(self) -> bool:
        return bool(self.enabled_at and self.secret_encrypted)

    def __str__(self) -> str:
        return f"MFA for {self.user_id} enabled={self.is_enabled}"


class MFARecoveryCode(models.Model):
    """Hashed, single-use MFA recovery code. Plaintext is never stored."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="mfa_recovery_codes"
    )
    code_hash = models.CharField(max_length=255)
    consumed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "account_mfa_recovery_codes"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"recovery code for {self.user_id}"
