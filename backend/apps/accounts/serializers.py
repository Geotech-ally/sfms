from rest_framework import serializers

from apps.accounts.models import User
from apps.schools.models import SchoolMembership


class UserMembershipSummarySerializer(serializers.ModelSerializer):
    school_id = serializers.UUIDField(source="school.id", read_only=True)
    school_name = serializers.CharField(source="school.name", read_only=True)
    school_code = serializers.CharField(source="school.code", read_only=True)
    school_status = serializers.CharField(source="school.status", read_only=True)

    class Meta:
        model = SchoolMembership
        fields = [
            "id",
            "school_id",
            "school_name",
            "school_code",
            "school_status",
            "role",
            "is_default",
        ]


class MeSerializer(serializers.ModelSerializer):
    memberships = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "full_name",
            "phone_number",
            "is_platform_admin",
            "memberships",
        ]

    def get_memberships(self, obj: User):
        qs = obj.school_memberships.select_related("school").filter(is_active=True)
        return UserMembershipSummarySerializer(qs, many=True).data
