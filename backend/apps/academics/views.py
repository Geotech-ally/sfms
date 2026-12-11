from rest_framework import viewsets

from apps.academics.models import (
    AcademicYear,
    ClassStaffAssignment,
    Department,
    SchoolClass,
    Stream,
    Term,
)
from apps.academics.serializers import (
    AcademicYearSerializer,
    ClassStaffAssignmentSerializer,
    DepartmentSerializer,
    SchoolClassSerializer,
    StreamSerializer,
    TermSerializer,
)
from apps.tenants.permissions import has_school_permission


class TenantScopedModelViewSet(viewsets.ModelViewSet):
    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [has_school_permission("academics.view")()]
        return [has_school_permission("school.settings.manage")()]

    def perform_create(self, serializer):
        serializer.save(school=self.request.active_school)


class AcademicYearViewSet(TenantScopedModelViewSet):
    serializer_class = AcademicYearSerializer

    def get_queryset(self):
        return AcademicYear.objects.all()


class TermViewSet(TenantScopedModelViewSet):
    serializer_class = TermSerializer

    def get_queryset(self):
        return Term.objects.select_related("academic_year").all()


class DepartmentViewSet(TenantScopedModelViewSet):
    serializer_class = DepartmentSerializer

    def get_queryset(self):
        return Department.objects.all()


class SchoolClassViewSet(TenantScopedModelViewSet):
    serializer_class = SchoolClassSerializer

    def get_queryset(self):
        queryset = SchoolClass.objects.all()
        if self.request.active_membership.role in ["TEACHER", "DEPUTY_PRINCIPAL"]:
            assigned_class_ids = ClassStaffAssignment.objects.filter(
                user=self.request.user,
                school=self.request.active_school,
                is_active=True,
            ).values_list("school_class_id", flat=True)
            queryset = queryset.filter(id__in=assigned_class_ids)
        return queryset


class StreamViewSet(TenantScopedModelViewSet):
    serializer_class = StreamSerializer

    def get_queryset(self):
        return Stream.objects.select_related("school_class").all()


class ClassStaffAssignmentViewSet(viewsets.ModelViewSet):
    serializer_class = ClassStaffAssignmentSerializer
    permission_classes = [has_school_permission("school.settings.manage")]

    def get_queryset(self):
        return ClassStaffAssignment.objects.select_related(
            "user", "school_class", "academic_year"
        ).all()

    def perform_create(self, serializer):
        serializer.save(school=self.request.active_school)
