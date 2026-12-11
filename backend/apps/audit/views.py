from rest_framework import generics

from apps.audit.models import AuditLog
from apps.audit.serializers import AuditLogSerializer
from apps.tenants.permissions import has_school_permission


class SchoolAuditLogListView(generics.ListAPIView):
    """Read-only, tenant-scoped audit trail for authorized school roles."""

    serializer_class = AuditLogSerializer
    permission_classes = [has_school_permission("audit.view")]

    def get_queryset(self):
        return AuditLog.objects.select_related("actor").filter(school=self.request.active_school)
