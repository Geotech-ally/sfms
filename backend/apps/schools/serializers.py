from rest_framework import serializers

from apps.schools.models import School, SchoolMembership


class SchoolSerializer(serializers.ModelSerializer):
    class Meta:
        model = School
        fields = [
            "id",
            "name",
            "code",
            "knec_code",
            "county",
            "sub_county",
            "email",
            "phone",
            "kra_pin",
            "currency",
            "status",
            "created_at",
        ]
        read_only_fields = ["id", "status", "created_at"]


class SchoolMembershipSerializer(serializers.ModelSerializer):
    user_email = serializers.EmailField(source="user.email", read_only=True)
    user_full_name = serializers.CharField(source="user.full_name", read_only=True)

    class Meta:
        model = SchoolMembership
        fields = [
            "id",
            "user",
            "user_email",
            "user_full_name",
            "school",
            "role",
            "is_active",
            "is_default",
            "created_at",
        ]
        read_only_fields = ["id", "school", "created_at"]
