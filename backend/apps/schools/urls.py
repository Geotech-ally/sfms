from django.urls import path

from apps.schools.views import (
    MySchoolsListView,
    PlatformSchoolCreateView,
    SchoolMembershipListCreateView,
)

app_name = "schools"

urlpatterns = [
    path("mine/", MySchoolsListView.as_view(), name="my-schools"),
    path("register/", PlatformSchoolCreateView.as_view(), name="register-school"),
    path("memberships/", SchoolMembershipListCreateView.as_view(), name="school-memberships"),
]
