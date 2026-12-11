from rest_framework import viewsets

from apps.academics.models import AcademicYear, Department, SchoolClass, Stream, Term
from apps.academics.serializers import (
    AcademicYearSerializer,
    DepartmentSerializer,
    SchoolClassSerializer,
    StreamSerializer,
    TermSerializer,
)
from apps.schools.models import SchoolRole
from apps.tenants.permissions import HasActiveSchoolMembership, has_school_role


class TenantScopedModelViewSet(viewsets.ModelViewSet):
    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [HasActiveSchoolMembership()]
        return [has_school_role(SchoolRole.SCHOOL_ADMIN, SchoolRole.PRINCIPAL)()]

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
        return SchoolClass.objects.all()


class StreamViewSet(TenantScopedModelViewSet):
    serializer_class = StreamSerializer

    def get_queryset(self):
        return Stream.objects.select_related("school_class").all()
