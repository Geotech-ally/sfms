from django.urls import path

from apps.integrations.views import DarajaCallbackView, InitiateSTKPushView

app_name = "integrations"

urlpatterns = [
    path("mpesa/stk-push/", InitiateSTKPushView.as_view(), name="mpesa-stk-push"),
    path("mpesa/callback/", DarajaCallbackView.as_view(), name="mpesa-callback"),
]
