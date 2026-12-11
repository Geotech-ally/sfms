from rest_framework import serializers

from apps.students.models import Guardian, Student, StudentEnrollment, StudentGuardian


class GuardianSerializer(serializers.ModelSerializer):
    class Meta:
        model = Guardian
        fields = ["id", "user", "full_name", "phone_number", "email", "national_id", "created_at"]
        read_only_fields = ["id", "created_at"]


class StudentSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)
    class_name = serializers.CharField(source="current_class.name", read_only=True, default=None)
    stream_name = serializers.CharField(source="current_stream.name", read_only=True, default=None)

    class Meta:
        model = Student
        fields = [
            "id",
            "admission_number",
            "first_name",
            "middle_name",
            "last_name",
            "full_name",
            "date_of_birth",
            "gender",
            "boarding_status",
            "current_class",
            "class_name",
            "current_stream",
            "stream_name",
            "status",
            "admission_date",
            "exit_date",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]


class StudentGuardianSerializer(serializers.ModelSerializer):
    class Meta:
        model = StudentGuardian
        fields = ["id", "student", "guardian", "relationship", "is_primary_payer"]
        read_only_fields = ["id"]


class StudentEnrollmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = StudentEnrollment
        fields = ["id", "student", "academic_year", "term", "school_class", "stream", "status"]
        read_only_fields = ["id"]
