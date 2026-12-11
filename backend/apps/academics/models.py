from django.db import models
from django.conf import settings

from apps.tenants.models import TenantAwareModel


class AcademicYear(TenantAwareModel):
    name = models.CharField(max_length=32)  # e.g., "2026"
    start_date = models.DateField()
    end_date = models.DateField()
    is_current = models.BooleanField(default=False, db_index=True)

    class Meta:
        db_table = "academic_years"
        ordering = ["-start_date"]
        constraints = [
            models.UniqueConstraint(fields=["school", "name"], name="uq_academic_year_school_name"),
            models.CheckConstraint(
                condition=models.Q(end_date__gt=models.F("start_date")),
                name="chk_academic_year_dates",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class Term(TenantAwareModel):
    academic_year = models.ForeignKey(AcademicYear, on_delete=models.PROTECT, related_name="terms")
    name = models.CharField(max_length=32)  # e.g., "Term 1"
    term_number = models.PositiveSmallIntegerField()
    start_date = models.DateField()
    end_date = models.DateField()
    is_current = models.BooleanField(default=False, db_index=True)

    class Meta:
        db_table = "terms"
        ordering = ["academic_year", "term_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["school", "academic_year", "term_number"],
                name="uq_term_school_year_num",
            ),
            models.CheckConstraint(
                condition=models.Q(end_date__gt=models.F("start_date")),
                name="chk_term_dates",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.academic_year.name} - {self.name}"


class Department(TenantAwareModel):
    name = models.CharField(max_length=120)
    code = models.CharField(max_length=24)

    class Meta:
        db_table = "departments"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["school", "code"], name="uq_department_school_code"),
        ]


class SchoolClass(TenantAwareModel):
    name = models.CharField(max_length=64)  # e.g., "Form 1", "Grade 10"
    level_order = models.PositiveSmallIntegerField(default=1)

    class Meta:
        db_table = "school_classes"
        ordering = ["level_order", "name"]
        constraints = [
            models.UniqueConstraint(fields=["school", "name"], name="uq_class_school_name"),
        ]

    def __str__(self) -> str:
        return self.name


class Stream(TenantAwareModel):
    school_class = models.ForeignKey(SchoolClass, on_delete=models.PROTECT, related_name="streams")
    name = models.CharField(max_length=64)  # e.g., "East", "North"

    class Meta:
        db_table = "streams"
        ordering = ["school_class__level_order", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["school", "school_class", "name"],
                name="uq_stream_school_class_name",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.school_class.name} {self.name}"


class ClassStaffAssignment(TenantAwareModel):
    """Limits teacher/deputy access to explicitly assigned school classes."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="class_assignments",
    )
    school_class = models.ForeignKey(
        SchoolClass,
        on_delete=models.CASCADE,
        related_name="staff_assignments",
    )
    academic_year = models.ForeignKey(
        AcademicYear,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="class_staff_assignments",
    )
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "class_staff_assignments"
        constraints = [
            models.UniqueConstraint(
                fields=["school", "user", "school_class", "academic_year"],
                name="uq_class_staff_assignment",
            ),
        ]
