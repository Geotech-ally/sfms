from rest_framework import serializers

from apps.academics.models import (
    AcademicYear,
    ClassStaffAssignment,
    Department,
    SchoolClass,
    Stream,
    Term,
)
from apps.schools.models import SchoolMembership, SchoolRole


class AcademicYearSerializer(serializers.ModelSerializer):
    class Meta:
        model = AcademicYear
        fields = ["id", "name", "start_date", "end_date", "is_current", "created_at"]
        read_only_fields = ["id", "created_at"]


class TermSerializer(serializers.ModelSerializer):
    class Meta:
        model = Term
        fields = ["id", "academic_year", "name", "term_number", "start_date", "end_date", "is_current"]
        read_only_fields = ["id"]


class DepartmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Department
        fields = ["id", "name", "code"]
        read_only_fields = ["id"]


class SchoolClassSerializer(serializers.ModelSerializer):
    class Meta:
        model = SchoolClass
        fields = ["id", "name", "level_order"]
        read_only_fields = ["id"]


class StreamSerializer(serializers.ModelSerializer):
    class Meta:
        model = Stream
        fields = ["id", "school_class", "name"]
        read_only_fields = ["id"]


class ClassStaffAssignmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = ClassStaffAssignment
        fields = ["id", "user", "school_class", "academic_year", "is_active"]
        read_only_fields = ["id"]

    def validate(self, attrs):
        request = self.context["request"]
        school = request.active_school
        user = attrs.get("user", getattr(self.instance, "user", None))
        school_class = attrs.get("school_class", getattr(self.instance, "school_class", None))
        academic_year = attrs.get("academic_year", getattr(self.instance, "academic_year", None))
        if not SchoolMembership.objects.filter(
            user=user,
            school=school,
            is_active=True,
            role__in=[SchoolRole.TEACHER, SchoolRole.DEPUTY_PRINCIPAL],
        ).exists():
            raise serializers.ValidationError(
                {"user": "Only active teachers or deputy principals in this school can be assigned."}
            )
        if school_class and school_class.school_id != school.id:
            raise serializers.ValidationError(
                {"school_class": "The class must belong to the active school."}
            )
        if academic_year and academic_year.school_id != school.id:
            raise serializers.ValidationError(
                {"academic_year": "The academic year must belong to the active school."}
            )
        return attrs
