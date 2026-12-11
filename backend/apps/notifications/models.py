from django.db import models

from apps.tenants.models import TenantAwareModel


class NotificationChannel(models.TextChoices):
    EMAIL = "EMAIL", "Email"
    SMS = "SMS", "SMS"


class NotificationStatus(models.TextChoices):
    QUEUED = "QUEUED", "Queued"
    SENT = "SENT", "Sent"
    FAILED = "FAILED", "Failed"


class NotificationLog(TenantAwareModel):
    channel = models.CharField(max_length=16, choices=NotificationChannel.choices)
    recipient = models.CharField(max_length=255)
    subject = models.CharField(max_length=255, blank=True, default="")
    message_preview = models.CharField(max_length=255)
    status = models.CharField(
        max_length=16, choices=NotificationStatus.choices, default=NotificationStatus.QUEUED
    )
    retry_count = models.PositiveSmallIntegerField(default=0)
    error_message = models.CharField(max_length=500, blank=True, default="")

    class Meta:
        db_table = "notification_logs"
        ordering = ["-created_at"]
