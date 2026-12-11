from django.conf import settings
from django.db import models

from apps.tenants.models import UUIDModel


class SchoolStatus(models.TextChoices):
    ONBOARDING = "ONBOARDING", "Onboarding"
    ACTIVE = "ACTIVE", "Active"
    SUSPENDED = "SUSPENDED", "Suspended"


class SchoolRole(models.TextChoices):
    SCHOOL_ADMIN = "SCHOOL_ADMIN", "School Administrator"
    PRINCIPAL = "PRINCIPAL", "Principal"
    BURSAR = "BURSAR", "Bursar"
    ACCOUNTANT = "ACCOUNTANT", "Accountant"
    ACCOUNTS_CLERK = "ACCOUNTS_CLERK", "Accounts Clerk"
    AUDITOR = "AUDITOR", "Internal Auditor"
    PARENT = "PARENT", "Parent / Guardian"


class School(UUIDModel):
    """Multi-tenant school entity; every tenant-owned record references this UUID."""

    name = models.CharField(max_length=255)
    code = models.CharField(max_length=32, unique=True)
    knec_code = models.CharField(max_length=32, blank=True, default="")
    county = models.CharField(max_length=100, blank=True, default="")
    sub_county = models.CharField(max_length=100, blank=True, default="")
    email = models.EmailField(max_length=255)
    phone = models.CharField(max_length=32, blank=True, default="")
    kra_pin = models.CharField(max_length=32, blank=True, default="")
    currency = models.CharField(max_length=3, default="KES")
    status = models.CharField(
        max_length=20,
        choices=SchoolStatus.choices,
        default=SchoolStatus.ONBOARDING,
        db_index=True,
    )

    class Meta:
        db_table = "schools"
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.code})"


class SchoolMembership(UUIDModel):
    """Authoritative link between a User and a School with an assigned RBAC role."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="school_memberships",
    )
    school = models.ForeignKey(
        School,
        on_delete=models.CASCADE,
        related_name="memberships",
    )
    role = models.CharField(max_length=32, choices=SchoolRole.choices)
    is_active = models.BooleanField(default=True, db_index=True)
    is_default = models.BooleanField(default=False)

    class Meta:
        db_table = "school_memberships"
        constraints = [
            models.UniqueConstraint(fields=["user", "school"], name="uq_membership_user_school"),
        ]
        indexes = [
            models.Index(fields=["school", "role", "is_active"], name="idx_membership_school_role"),
        ]

    def __str__(self) -> str:
        return f"{self.user_id} -> {self.school_id} ({self.role})"
