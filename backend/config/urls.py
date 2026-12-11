from apps.accounts.auth_views import (
    AccountActivationView,
    AuthCsrfView,
    AuthLoginView,
    AuthLogoutView,
    AuthTokenRefreshView,
    PasswordChangeView,
    PasswordResetConfirmView,
    PasswordResetRequestView,
)
from django.contrib import admin
from django.db import connection
from django.http import JsonResponse
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView


def health_check(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        return JsonResponse({"status": "healthy", "database": "ok"})
    except Exception as exc:
        return JsonResponse({"status": "unhealthy", "detail": str(exc)}, status=503)


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health_check, name="health-check"),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path(
        "api/docs/",
        SpectacularSwaggerView.as_view(url_name="schema"),
        name="swagger-ui",
    ),
    path("api/v1/auth/csrf/", AuthCsrfView.as_view(), name="auth-csrf"),
    path("api/v1/auth/login/", AuthLoginView.as_view(), name="auth-login"),
    path("api/v1/auth/token/", AuthLoginView.as_view(), name="token_obtain_pair"),
    path(
        "api/v1/auth/token/refresh/",
        AuthTokenRefreshView.as_view(),
        name="token_refresh",
    ),
    path("api/v1/auth/logout/", AuthLogoutView.as_view(), name="auth-logout"),
    path(
        "api/v1/auth/password-reset/",
        PasswordResetRequestView.as_view(),
        name="password-reset",
    ),
    path(
        "api/v1/auth/password-reset/confirm/",
        PasswordResetConfirmView.as_view(),
        name="password-reset-confirm",
    ),
    path(
        "api/v1/auth/activate/",
        AccountActivationView.as_view(),
        name="account-activate",
    ),
    path(
        "api/v1/auth/password-change/",
        PasswordChangeView.as_view(),
        name="password-change",
    ),
    path("api/v1/accounts/", include("apps.accounts.urls")),
    path("api/v1/schools/", include("apps.schools.urls")),
    path("api/v1/audit/", include("apps.audit.urls")),
    path("api/v1/academics/", include("apps.academics.urls")),
    path("api/v1/students/", include("apps.students.urls")),
    path("api/v1/accounting/", include("apps.accounting.urls")),
    path("api/v1/fees/", include("apps.fees.urls")),
    path("api/v1/payments/", include("apps.payments.urls")),
    path("api/v1/integrations/", include("apps.integrations.urls")),
    path("api/v1/suppliers/", include("apps.suppliers.urls")),
    path("api/v1/expenses/", include("apps.expenses.urls")),
    path("api/v1/budgets/", include("apps.budgets.urls")),
    path("api/v1/reporting/", include("apps.reporting.urls")),
    path("api/v1/subscriptions/", include("apps.subscriptions.urls")),
]
