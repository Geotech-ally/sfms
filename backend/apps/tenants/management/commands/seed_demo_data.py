from datetime import date
from decimal import Decimal
import os

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.academics.models import AcademicYear, SchoolClass, Term
from apps.accounting.models import Account, AccountingPeriod, AccountType, FinancialYear
from apps.accounts.models import User
from apps.fees.models import FeeCategory, FeeStructure, FeeStructureLine
from apps.schools.models import School, SchoolMembership, SchoolRole, SchoolStatus
from apps.students.models import BoardingStatus, Student
from apps.subscriptions.models import BillingCycle, SchoolSubscription, SubscriptionPlan, SubscriptionStatus
from apps.tenants.context import tenant_context


class Command(BaseCommand):
    help = "Seeds idempotent development/demo data for local SFMS inspection."

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Demo data can only be seeded when DEBUG=True.")

        demo_password = os.environ.get("SFMS_DEMO_PASSWORD", "DemoSchool!2026")
        if len(demo_password) < 12:
            raise CommandError("SFMS_DEMO_PASSWORD must contain at least 12 characters.")

        bursar_user, _ = User.objects.get_or_create(
            email="bursar@siayahigh.ac.ke",
            defaults={
                "full_name": "Jane Otieno (Bursar)",
                "phone_number": "+254700000001",
            },
        )
        bursar_user.full_name = "Jane Otieno (Bursar)"
        bursar_user.phone_number = "+254700000001"
        bursar_user.is_active = True
        bursar_user.is_platform_admin = False
        bursar_user.is_staff = False
        bursar_user.is_superuser = False
        bursar_user.set_password(demo_password)
        bursar_user.save()

        principal_user, _ = User.objects.get_or_create(
            email="principal@siayahigh.ac.ke",
            defaults={
                "full_name": "Samuel Ochieng (Principal)",
                "phone_number": "+254700000002",
            },
        )
        principal_user.full_name = "Samuel Ochieng (Principal)"
        principal_user.phone_number = "+254700000002"
        principal_user.is_active = True
        principal_user.is_platform_admin = False
        principal_user.is_staff = False
        principal_user.is_superuser = False
        principal_user.set_password(demo_password)
        principal_user.save()

        school, _ = School.objects.get_or_create(
            code="SIAYA-DEMO-01",
            defaults={
                "name": "Siaya Demo Secondary School",
                "knec_code": "42700001",
                "county": "Siaya",
                "sub_county": "Bondo",
                "email": "info@siayahigh.ac.ke",
                "phone": "+254700000000",
                "currency": "KES",
                "status": SchoolStatus.ACTIVE,
            },
        )

        SchoolMembership.objects.update_or_create(
            user=bursar_user,
            school=school,
            defaults={"role": SchoolRole.SCHOOL_ADMIN, "is_active": True, "is_default": True},
        )
        SchoolMembership.objects.update_or_create(
            user=principal_user,
            school=school,
            defaults={"role": SchoolRole.PRINCIPAL, "is_active": True, "is_default": True},
        )

        plan, _ = SubscriptionPlan.objects.get_or_create(
            code="STANDARD-ANNUAL",
            defaults={
                "name": "Standard Secondary Plan",
                "monthly_price_kes": Decimal("8500.0000"),
                "annual_price_kes": Decimal("85000.0000"),
                "max_students": 1200,
            },
        )
        SchoolSubscription.objects.get_or_create(
            school=school,
            defaults={
                "plan": plan,
                "billing_cycle": BillingCycle.ANNUAL,
                "status": SubscriptionStatus.ACTIVE,
                "current_period_start": date(2026, 1, 1),
                "current_period_end": date(2026, 12, 31),
            },
        )

        with tenant_context(school.id):
            fy, _ = FinancialYear.objects.get_or_create(
                school=school,
                name="FY 2026",
                defaults={"start_date": date(2026, 1, 1), "end_date": date(2026, 12, 31)},
            )
            AccountingPeriod.objects.get_or_create(
                school=school,
                financial_year=fy,
                name="Term 1 2026",
                defaults={"start_date": date(2026, 1, 1), "end_date": date(2026, 4, 30)},
            )
            Account.objects.get_or_create(
                school=school,
                code="1010",
                defaults={"name": "KCB Tuition Bank Account", "account_type": AccountType.ASSET, "is_system": True},
            )
            Account.objects.get_or_create(
                school=school,
                code="1200",
                defaults={"name": "Student Fees Receivable", "account_type": AccountType.ASSET, "is_system": True},
            )
            tuition_acc, _ = Account.objects.get_or_create(
                school=school,
                code="4010",
                defaults={"name": "Tuition Fees Income", "account_type": AccountType.INCOME, "is_system": True},
            )
            Account.objects.get_or_create(
                school=school,
                code="5010",
                defaults={"name": "Boarding & Catering Expenses", "account_type": AccountType.EXPENSE},
            )

            ay, _ = AcademicYear.objects.get_or_create(
                school=school,
                name="2026",
                defaults={"start_date": date(2026, 1, 5), "end_date": date(2026, 11, 20), "is_current": True},
            )
            term, _ = Term.objects.get_or_create(
                school=school,
                academic_year=ay,
                term_number=1,
                defaults={
                    "name": "Term 1",
                    "start_date": date(2026, 1, 5),
                    "end_date": date(2026, 4, 10),
                    "is_current": True,
                },
            )
            form1, _ = SchoolClass.objects.get_or_create(
                school=school, name="Form 1", defaults={"level_order": 1}
            )

            tuition_cat, _ = FeeCategory.objects.get_or_create(
                school=school,
                code="TUITION",
                defaults={"name": "Tuition & Learning Materials", "income_account": tuition_acc},
            )
            fs, _ = FeeStructure.objects.get_or_create(
                school=school,
                academic_year=ay,
                term=term,
                school_class=form1,
                boarding_status=BoardingStatus.BOARDER,
                defaults={"name": "Form 1 Boarder - Term 1 2026"},
            )
            if not fs.lines.exists():
                FeeStructureLine.objects.create(
                    school=school,
                    fee_structure=fs,
                    category=tuition_cat,
                    amount=Decimal("20000.0000"),
                )

            Student.objects.get_or_create(
                school=school,
                admission_number="ADM-2026-001",
                defaults={
                    "first_name": "Achieng",
                    "last_name": "Ouma",
                    "current_class": form1,
                    "boarding_status": BoardingStatus.BOARDER,
                },
            )

        self.stdout.write(self.style.SUCCESS("SFMS demo data seeded successfully."))
