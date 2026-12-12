"""Asynchronous delivery of password-reset / activation emails.

The raw action token is read from its short-lived encrypted copy on the
AuthActionToken row (cleared after send/consume/supersede) so task
arguments never carry credential material. Failures are audited and the
task retries with backoff; exhausted retries leave an
AUTH_ACTION_EMAIL_FAILED audit row for monitoring/alerting.
"""

import logging

from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone

from apps.accounts.models import AuthActionToken, AuthActionTokenPurpose
from apps.accounts.security import action_link, decrypt_secret
from apps.audit.services import record_audit_event
from config.celery import TenantAwareTask

logger = logging.getLogger(__name__)


@shared_task(base=TenantAwareTask, bind=True, max_retries=3)
def send_auth_action_email_task(self, token_id: str) -> str:
    record = (
        AuthActionToken.objects.select_related("user")
        .filter(id=token_id)
        .first()
    )
    if record is None or record.consumed_at is not None:
        return "SKIPPED"
    if record.expires_at <= timezone.now() or not record.encrypted_token:
        return "SKIPPED"
    user = record.user
    activation = record.purpose == AuthActionTokenPurpose.ACCOUNT_ACTIVATION
    try:
        raw_token = decrypt_secret(record.encrypted_token)
        if not raw_token:
            return "SKIPPED"
        link = action_link(user, raw_token, record.purpose)
        verb = "activate your SFMS account" if activation else "reset your SFMS password"
        send_mail(
            subject="Activate your SFMS account" if activation else "Reset your SFMS password",
            message=f"Use this link to {verb}:\n\n{link}\n\nIf you did not request this, ignore this email.",
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[user.email],
            fail_silently=False,
        )
    except Exception as exc:
        record_audit_event(
            actor=user,
            action="AUTH_ACTION_EMAIL_FAILED",
            resource_type="AuthActionToken",
            resource_id=str(record.id),
            metadata={
                "purpose": record.purpose,
                "attempt": self.request.retries + 1,
                "error": type(exc).__name__,
            },
        )
        logger.warning(
            "auth action email failed purpose=%s attempt=%s error=%s",
            record.purpose,
            self.request.retries + 1,
            exc,
        )
        raise self.retry(exc=exc, countdown=30 * (2**self.request.retries))

    record.encrypted_token = ""
    record.save(update_fields=["encrypted_token"])
    record_audit_event(
        actor=user,
        action="AUTH_ACTION_EMAIL_SENT",
        resource_type="AuthActionToken",
        resource_id=str(record.id),
        metadata={"purpose": record.purpose},
    )
    return "SENT"
