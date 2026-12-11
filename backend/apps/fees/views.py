from datetime import date

from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.fees.models import (
    FeeAdjustment,
    FeeCategory,
    FeeStructure,
    FeeStructureLine,
    StudentInvoice,
)
from apps.fees.serializers import (
    FeeAdjustmentSerializer,
    FeeCategorySerializer,
    FeeStructureLineSerializer,
    FeeStructureSerializer,
    StudentInvoiceSerializer,
)
from apps.fees.services import calculate_student_balance, generate_invoice_from_structure
from apps.schools.models import SchoolRole
from apps.students.models import Student
from apps.tenants.permissions import HasActiveSchoolMembership, has_school_role

FEE_ADMIN_ROLES = (
    SchoolRole.SCHOOL_ADMIN,
    SchoolRole.PRINCIPAL,
    SchoolRole.BURSAR,
    SchoolRole.ACCOUNTANT,
)


class FeeCategoryViewSet(viewsets.ModelViewSet):
    serializer_class = FeeCategorySerializer
    permission_classes = [has_school_role(*FEE_ADMIN_ROLES)]

    def get_queryset(self):
        return FeeCategory.objects.all()

    def perform_create(self, serializer):
        serializer.save(school=self.request.active_school)


class FeeStructureViewSet(viewsets.ModelViewSet):
    serializer_class = FeeStructureSerializer
    permission_classes = [has_school_role(*FEE_ADMIN_ROLES)]

    def get_queryset(self):
        return FeeStructure.objects.prefetch_related("lines__category").all()

    def perform_create(self, serializer):
        serializer.save(school=self.request.active_school)


class FeeStructureLineViewSet(viewsets.ModelViewSet):
    serializer_class = FeeStructureLineSerializer
    permission_classes = [has_school_role(*FEE_ADMIN_ROLES)]

    def get_queryset(self):
        return FeeStructureLine.objects.all()

    def perform_create(self, serializer):
        serializer.save(school=self.request.active_school)


class StudentInvoiceViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = StudentInvoiceSerializer

    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [HasActiveSchoolMembership()]
        return [has_school_role(*FEE_ADMIN_ROLES)()]

    def get_queryset(self):
        qs = StudentInvoice.objects.select_related("student").prefetch_related("lines").all()
        if self.request.active_membership.role == SchoolRole.PARENT:
            qs = qs.filter(student__guardian_links__guardian__user=self.request.user).distinct()
        return qs

    @action(detail=False, methods=["post"], url_path="generate")
    def generate(self, request):
        try:
            student = Student.objects.get(id=request.data["student_id"])
            structure = FeeStructure.objects.get(id=request.data["fee_structure_id"])
            issue_dt = date.fromisoformat(request.data.get("issue_date", date.today().isoformat()))
            invoice = generate_invoice_from_structure(
                school=request.active_school,
                student=student,
                fee_structure=structure,
                issue_date=issue_dt,
                actor=request.user,
            )
        except (KeyError, ValueError, Student.DoesNotExist, FeeStructure.DoesNotExist) as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(StudentInvoiceSerializer(invoice).data, status=status.HTTP_201_CREATED)


class FeeAdjustmentViewSet(viewsets.ModelViewSet):
    serializer_class = FeeAdjustmentSerializer
    permission_classes = [has_school_role(*FEE_ADMIN_ROLES)]

    def get_queryset(self):
        return FeeAdjustment.objects.all()

    def perform_create(self, serializer):
        serializer.save(school=self.request.active_school, created_by=self.request.user)


class StudentFeeStatementView(APIView):
    permission_classes = [HasActiveSchoolMembership]

    def get(self, request, student_id):
        qs = Student.objects.filter(id=student_id)
        if request.active_membership.role == SchoolRole.PARENT:
            qs = qs.filter(guardian_links__guardian__user=request.user)
        student = qs.first()
        if student is None:
            return Response({"detail": "Student not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(calculate_student_balance(school=request.active_school, student=student))
