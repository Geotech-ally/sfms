import os

from celery import Celery, Task
from celery.signals import task_postrun, task_prerun

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.local")

app = Celery("sfms")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()


class TenantAwareTask(Task):
    """Base Celery task enforcing explicit tenant context propagation."""

    abstract = True

    def apply_async(self, args=None, kwargs=None, **options):
        from apps.tenants.context import get_current_school_id

        headers = dict(options.get("headers") or {})
        if "school_id" not in headers:
            current_school_id = get_current_school_id()
            if current_school_id is not None:
                headers["school_id"] = str(current_school_id)
        options["headers"] = headers
        return super().apply_async(args=args, kwargs=kwargs, **options)


@task_prerun.connect
def bind_tenant_context_from_task(sender=None, task=None, **kwargs):
    from uuid import UUID

    from apps.tenants.context import clear_current_school_id, set_current_school_id

    clear_current_school_id()
    request = getattr(task, "request", None)
    headers = getattr(request, "headers", None) or {}
    school_id_raw = headers.get("school_id")
    if school_id_raw:
        set_current_school_id(UUID(str(school_id_raw)))


@task_postrun.connect
def clear_tenant_context_after_task(**kwargs):
    from apps.tenants.context import clear_current_school_id

    clear_current_school_id()
