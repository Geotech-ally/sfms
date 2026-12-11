from django.conf import settings
from django.db import models

from apps.academics.models import AcademicYear, SchoolClass, Stream, Term
from apps.tenants.models import TenantAwareModel


class StudentStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Active"
    TRANSFERRED = "TRANSFERRED", "Transferred"
    GRADUATED = "GRADUATED", "Graduated"
    WITHDRAWN = "WITHDRAWN", "Withdrawn"
    SUSPENDED = "SUSPENDED", "Suspended"


class BoardingStatus(models.TextChoices):
    BOARDER = "BOARDER", "Boarder"
    DAY = "DAY", "Day Scholar"


class Guardian(TenantAwareModel):
    """Parent or guardian record; optionally linked to a portal User account."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="guardian_profiles",
    )
    full_name = models.CharField(max_length=255)
    phone_number = models.CharField(max_length=32, db_index=True)
    email = models.EmailField(max_length=255, blank=True, default="")
    national_id = models.CharField(max_length=32, blank=True, default="")

    class Meta:
        db_table = "guardians"
        ordering = ["full_name"]

    def __str__(self) -> str:
        return f"{self.full_name} ({self.phone_number})"


class Student(TenantAwareModel):
    admission_number = models.CharField(max_length=48, db_index=True)
    first_name = models.CharField(max_length=100)
    middle_name = models.CharField(max_length=100, blank=True, default="")
    last_name = models.CharField(max_length=100)
    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=16, blank=True, default="")
    boarding_status = models.CharField(
        max_length=16,
        choices=BoardingStatus.choices,
        default=BoardingStatus.BOARDER,
    )
    current_class = models.ForeignKey(
        SchoolClass, on_delete=models.PROTECT, null=True, blank=True, related_name="students"
    )
    current_stream = models.ForeignKey(
        Stream, on_delete=models.PROTECT, null=True, blank=True, related_name="students"
    )
    status = models.CharField(
        max_length=20,
        choices=StudentStatus.choices,
        default=StudentStatus.ACTIVE,
        db_index=True,
    )
    admission_date = models.DateField(null=True, blank=True)
    exit_date = models.DateField(null=True, blank=True)
    guardians = models.ManyToManyField(
        Guardian, through="StudentGuardian", related_name="students"
    )

    class Meta:
        db_table = "students"
        ordering = ["admission_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["school", "admission_number"],
                name="uq_student_school_adm",
            ),
        ]

    @property
    def full_name(self) -> str:
        parts = [self.first_name, self.middle_name, self.last_name]
        return " ".join(p for p in parts if p)

    def __str__(self) -> str:
        return f"{self.admission_number} - {self.full_name}"


class StudentGuardian(TenantAwareModel):
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="guardian_links")
    guardian = models.ForeignKey(Guardian, on_delete=models.CASCADE, related_name="student_links")
    relationship = models.CharField(max_length=32, default="PARENT")
    is_primary_payer = models.BooleanField(default=True)

    class Meta:
        db_table = "student_guardians"
        constraints = [
            models.UniqueConstraint(
                fields=["school", "student", "guardian"],
                name="uq_student_guardian_link",
            ),
        ]


class StudentEnrollment(TenantAwareModel):
    """Preserves historical class/stream/term placement even after promotion, transfer, or exit."""

    student = models.ForeignKey(Student, on_delete=models.PROTECT, related_name="enrollments")
    academic_year = models.ForeignKey(AcademicYear, on_delete=models.PROTECT)
    term = models.ForeignKey(Term, on_delete=models.PROTECT)
    school_class = models.ForeignKey(SchoolClass, on_delete=models.PROTECT)
    stream = models.ForeignKey(Stream, on_delete=models.PROTECT, null=True, blank=True)
    status = models.CharField(max_length=20, choices=StudentStatus.choices, default=StudentStatus.ACTIVE)

    class Meta:
        db_table = "student_enrollments"
        constraints = [
            models.UniqueConstraint(
                fields=["school", "student", "academic_year", "term"],
                name="uq_enrollment_student_term",
            ),
        ]
