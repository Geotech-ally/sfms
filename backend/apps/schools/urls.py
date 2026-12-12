from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.schools.views import (
    MySchoolsListView,
    PlatformSchoolOnboardingView,
    PlatformSchoolCreateView,
    SchoolMembershipDetailView,
    SchoolMembershipListCreateView,
    SchoolRoleDefinitionViewSet,
)
from apps.schools.invitation_views import SchoolInvitationView

app_name = "schools"

router = DefaultRouter()
router.register("roles", SchoolRoleDefinitionViewSet, basename="school-roles")

urlpatterns = [
    path("", include(router.urls)),
    path("mine/", MySchoolsListView.as_view(), name="my-schools"),
    path("register/", PlatformSchoolCreateView.as_view(), name="register-school"),
    path("onboard/", PlatformSchoolOnboardingView.as_view(), name="onboard-school"),
    path("memberships/", SchoolMembershipListCreateView.as_view(), name="school-memberships"),
    path("memberships/<uuid:pk>/", SchoolMembershipDetailView.as_view(), name="school-membership-detail"),
    path("invitations/", SchoolInvitationView.as_view(), name="school-invitations"),
]
