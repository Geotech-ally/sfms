from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.students.views import (
    GuardianViewSet,
    StudentEnrollmentViewSet,
    StudentGuardianViewSet,
    StudentViewSet,
)

app_name = "students"

router = DefaultRouter()
router.register("students", StudentViewSet, basename="student")
router.register("guardians", GuardianViewSet, basename="guardian")
router.register("guardian-links", StudentGuardianViewSet, basename="student-guardian")
router.register("enrollments", StudentEnrollmentViewSet, basename="student-enrollment")

urlpatterns = [path("", include(router.urls))]
