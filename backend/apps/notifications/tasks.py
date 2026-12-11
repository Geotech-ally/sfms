from celery import shared_task
from django.core.mail import send_mail

from apps.notifications.models import NotificationChannel, NotificationLog, NotificationStatus
from config.celery import TenantAwareTask


@shared_task(base=TenantAwareTask, bind=True, max_retries=3)
def dispatch_notification_task(self, notification_id: str) -> str:
    log = NotificationLog.objects.filter(id=notification_id).first()
    if log is None:
        return "NOT_FOUND"
    try:
        if log.channel == NotificationChannel.EMAIL:
            send_mail(
                subject=log.subject or "SFMS Notification",
                message=log.message_preview,
                from_email=None,
                recipient_list=[log.recipient],
                fail_silently=False,
            )
        log.status = NotificationStatus.SENT
        log.save(update_fields=["status", "updated_at"])
        return "SENT"
    except Exception as exc:
        log.retry_count += 1
        log.status = NotificationStatus.FAILED
        log.error_message = str(exc)[:500]
        log.save(update_fields=["retry_count", "status", "error_message", "updated_at"])
        raise self.retry(exc=exc, countdown=60)
