from django.urls import path

from apps.accounts.views import MeView, SelectSchoolView

app_name = "accounts"

urlpatterns = [
    path("me/", MeView.as_view(), name="me"),
    path("select-school/", SelectSchoolView.as_view(), name="select-school"),
]
