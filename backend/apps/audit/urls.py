from django.urls import path

from apps.audit.views import SchoolAuditLogListView

app_name = "audit"

urlpatterns = [
    path("", SchoolAuditLogListView.as_view(), name="school-audit-logs"),
]
