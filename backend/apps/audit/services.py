from typing import Any, Optional

from apps.audit.models import AuditLog


def _extract_client_ip(request) -> Optional[str]:
    if request is None:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def record_audit_event(
    *,
    action: str,
    resource_type: str,
    resource_id: str,
    actor=None,
    school=None,
    request=None,
    metadata: Optional[dict[str, Any]] = None,
) -> AuditLog:
    user_agent = ""
    if request is not None:
        user_agent = (request.META.get("HTTP_USER_AGENT") or "")[:512]

    return AuditLog.objects.create(
        school=school,
        actor=actor,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        ip_address=_extract_client_ip(request),
        user_agent=user_agent,
        metadata=metadata or {},
    )
