import csv
import io

from django.db import transaction
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.audit.services import record_audit_event
from apps.academics.models import ClassStaffAssignment
from apps.schools.models import SchoolRole
from apps.students.models import Guardian, Student, StudentEnrollment, StudentGuardian
from apps.students.serializers import (
    GuardianSerializer,
    StudentEnrollmentSerializer,
    StudentGuardianSerializer,
    StudentSerializer,
)
from apps.tenants.permissions import has_school_permission


class StudentViewSet(viewsets.ModelViewSet):
    serializer_class = StudentSerializer
    filterset_fields = ["status", "boarding_status", "current_class", "current_stream"]
    search_fields = ["admission_number", "first_name", "last_name"]

    def get_permissions(self):
        permission_by_action = {
            "list": "students.view",
            "retrieve": "students.view",
            "create": "students.create",
            "update": "students.update",
            "partial_update": "students.update",
            "destroy": "students.delete",
            "bulk_import": "students.create",
        }
        return [has_school_permission(permission_by_action[self.action])()]

    def get_queryset(self):
        qs = Student.objects.select_related("current_class", "current_stream").all()
        if self.request.active_membership.role == SchoolRole.PARENT:
            qs = qs.filter(guardian_links__guardian__user=self.request.user).distinct()
        elif self.request.active_membership.role in [
            SchoolRole.TEACHER,
            SchoolRole.DEPUTY_PRINCIPAL,
        ]:
            assigned_class_ids = ClassStaffAssignment.objects.filter(
                user=self.request.user,
                school=self.request.active_school,
                is_active=True,
            ).values_list("school_class_id", flat=True)
            qs = qs.filter(current_class_id__in=assigned_class_ids)
        return qs

    def perform_create(self, serializer):
        student = serializer.save(school=self.request.active_school)
        record_audit_event(
            actor=self.request.user,
            school=self.request.active_school,
            action="STUDENT_CREATED",
            resource_type="Student",
            resource_id=str(student.id),
            request=self.request,
            metadata={"admission_number": student.admission_number},
        )

    @action(detail=False, methods=["post"], url_path="bulk-import")
    def bulk_import(self, request):
        upload = request.FILES.get("file")
        if not upload:
            return Response({"detail": "CSV file is required."}, status=status.HTTP_400_BAD_REQUEST)
        decoded = upload.read().decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(decoded))
        created_count = 0
        with transaction.atomic():
            for row in reader:
                adm = (row.get("admission_number") or "").strip()
                if not adm:
                    continue
                _, created = Student.objects.get_or_create(
                    school=request.active_school,
                    admission_number=adm,
                    defaults={
                        "first_name": (row.get("first_name") or "").strip(),
                        "middle_name": (row.get("middle_name") or "").strip(),
                        "last_name": (row.get("last_name") or "").strip(),
                        "boarding_status": (row.get("boarding_status") or "BOARDER").strip(),
                    },
                )
                if created:
                    created_count += 1
        return Response({"created_count": created_count}, status=status.HTTP_201_CREATED)


class GuardianViewSet(viewsets.ModelViewSet):
    serializer_class = GuardianSerializer

    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [has_school_permission("students.view")()]
        return [has_school_permission("students.update")()]

    def get_queryset(self):
        qs = Guardian.objects.all()
        if self.request.active_membership.role == SchoolRole.PARENT:
            qs = qs.filter(user=self.request.user)
        return qs

    def perform_create(self, serializer):
        serializer.save(school=self.request.active_school)


class StudentGuardianViewSet(viewsets.ModelViewSet):
    serializer_class = StudentGuardianSerializer
    permission_classes = [has_school_permission("students.update")]

    def get_queryset(self):
        return StudentGuardian.objects.all()

    def perform_create(self, serializer):
        serializer.save(school=self.request.active_school)


class StudentEnrollmentViewSet(viewsets.ModelViewSet):
    serializer_class = StudentEnrollmentSerializer
    permission_classes = [has_school_permission("students.update")]

    def get_queryset(self):
        return StudentEnrollment.objects.all()

    def perform_create(self, serializer):
        serializer.save(school=self.request.active_school)
