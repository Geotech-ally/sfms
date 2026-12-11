from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.academics.views import (
    AcademicYearViewSet,
    ClassStaffAssignmentViewSet,
    DepartmentViewSet,
    SchoolClassViewSet,
    StreamViewSet,
    TermViewSet,
)

app_name = "academics"

router = DefaultRouter()
router.register("years", AcademicYearViewSet, basename="academic-year")
router.register("terms", TermViewSet, basename="term")
router.register("departments", DepartmentViewSet, basename="department")
router.register("classes", SchoolClassViewSet, basename="school-class")
router.register("streams", StreamViewSet, basename="stream")
router.register("class-staff-assignments", ClassStaffAssignmentViewSet, basename="class-staff-assignment")

urlpatterns = [path("", include(router.urls))]
