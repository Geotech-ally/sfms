import os
from datetime import date
from decimal import Decimal

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.academics.models import AcademicYear, ClassStaffAssignment, SchoolClass, Term
from apps.accounting.models import Account, AccountingPeriod, AccountType, FinancialYear
from apps.accounts.models import User
from apps.fees.models import FeeCategory, FeeStructure, FeeStructureLine
from apps.rbac.services import ensure_rbac_definitions, ensure_school_roles
from apps.schools.models import School, SchoolMembership, SchoolRole, SchoolStatus
from apps.students.models import BoardingStatus, Guardian, Student, StudentGuardian
from apps.subscriptions.models import (
    BillingCycle,
    SchoolSubscription,
    SubscriptionPlan,
    SubscriptionStatus,
)
from apps.tenants.context import tenant_context


class Command(BaseCommand):
    help = "Seeds idempotent development/demo data for local SFMS inspection."

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Demo data can only be seeded when DEBUG=True.")

        demo_password = os.environ.get("SFMS_DEMO_PASSWORD", "DemoSchool!2026")
        if len(demo_password) < 12:
            raise CommandError(
                "SFMS_DEMO_PASSWORD must contain at least 12 characters."
            )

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
        ensure_rbac_definitions()
        ensure_school_roles(school)

        demo_accounts = [
            (
                "schooladmin@siayahigh.ac.ke",
                "Lucy Akinyi (School Admin)",
                "+254700000001",
                SchoolRole.SCHOOL_ADMIN,
                False,
            ),
            (
                "principal@siayahigh.ac.ke",
                "Samuel Ochieng (Principal)",
                "+254700000002",
                SchoolRole.PRINCIPAL,
                False,
            ),
            (
                "deputy@siayahigh.ac.ke",
                "David Omondi (Deputy Principal)",
                "+254700000003",
                SchoolRole.DEPUTY_PRINCIPAL,
                False,
            ),
            (
                "bursar@siayahigh.ac.ke",
                "Jane Otieno (Bursar)",
                "+254700000004",
                SchoolRole.BURSAR,
                False,
            ),
            (
                "accountant@siayahigh.ac.ke",
                "Mary Atieno (Accountant)",
                "+254700000005",
                SchoolRole.ACCOUNTANT,
                False,
            ),
            (
                "cashier@siayahigh.ac.ke",
                "Peter Ouma (Cashier)",
                "+254700000006",
                SchoolRole.CASHIER,
                False,
            ),
            (
                "teacher@siayahigh.ac.ke",
                "Grace Achieng (Teacher)",
                "+254700000007",
                SchoolRole.TEACHER,
                False,
            ),
            (
                "accounts.clerk@siayahigh.ac.ke",
                "Paul Otieno (Accounts Clerk)",
                "+254700000008",
                SchoolRole.ACCOUNTS_CLERK,
                False,
            ),
            (
                "auditor@siayahigh.ac.ke",
                "Rose Wanjiku (Auditor)",
                "+254700000009",
                SchoolRole.AUDITOR,
                False,
            ),
            (
                "parent@siayahigh.ac.ke",
                "Mary Ouma (Parent)",
                "+254700000010",
                SchoolRole.PARENT,
                False,
            ),
            (
                "platformadmin@siayahigh.ac.ke",
                "Alex Mwangi (Platform Admin)",
                "+254700000011",
                None,
                True,
            ),
        ]
        users = {}
        for email, full_name, phone_number, role, is_platform_admin in demo_accounts:
            user, _ = User.objects.get_or_create(
                email=email,
                defaults={"full_name": full_name, "phone_number": phone_number},
            )
            user.full_name = full_name
            user.phone_number = phone_number
            user.is_active = True
            user.is_platform_admin = is_platform_admin
            user.is_staff = False
            user.is_superuser = False
            user.set_password(demo_password)
            user.save()
            users[email] = user

            if role:
                SchoolMembership.objects.update_or_create(
                    user=user,
                    school=school,
                    defaults={"role": role, "is_active": True, "is_default": True},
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
                defaults={
                    "start_date": date(2026, 1, 1),
                    "end_date": date(2026, 12, 31),
                },
            )
            AccountingPeriod.objects.get_or_create(
                school=school,
                financial_year=fy,
                name="Term 1 2026",
                defaults={
                    "start_date": date(2026, 1, 1),
                    "end_date": date(2026, 4, 30),
                },
            )
            Account.objects.get_or_create(
                school=school,
                code="1010",
                defaults={
                    "name": "KCB Tuition Bank Account",
                    "account_type": AccountType.ASSET,
                    "is_system": True,
                },
            )
            Account.objects.get_or_create(
                school=school,
                code="1200",
                defaults={
                    "name": "Student Fees Receivable",
                    "account_type": AccountType.ASSET,
                    "is_system": True,
                },
            )
            tuition_acc, _ = Account.objects.get_or_create(
                school=school,
                code="4010",
                defaults={
                    "name": "Tuition Fees Income",
                    "account_type": AccountType.INCOME,
                    "is_system": True,
                },
            )
            Account.objects.get_or_create(
                school=school,
                code="5010",
                defaults={
                    "name": "Boarding & Catering Expenses",
                    "account_type": AccountType.EXPENSE,
                },
            )

            ay, _ = AcademicYear.objects.get_or_create(
                school=school,
                name="2026",
                defaults={
                    "start_date": date(2026, 1, 5),
                    "end_date": date(2026, 11, 20),
                    "is_current": True,
                },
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
                defaults={
                    "name": "Tuition & Learning Materials",
                    "income_account": tuition_acc,
                },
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

            student, _ = Student.objects.get_or_create(
                school=school,
                admission_number="ADM-2026-001",
                defaults={
                    "first_name": "Achieng",
                    "last_name": "Ouma",
                    "current_class": form1,
                    "boarding_status": BoardingStatus.BOARDER,
                },
            )
            guardian_user = users["parent@siayahigh.ac.ke"]
            guardian, _ = Guardian.objects.get_or_create(
                school=school,
                user=guardian_user,
                defaults={
                    "full_name": guardian_user.full_name,
                    "phone_number": guardian_user.phone_number,
                    "email": guardian_user.email,
                },
            )
            StudentGuardian.objects.get_or_create(
                school=school,
                student=student,
                guardian=guardian,
                defaults={"relationship": "PARENT", "is_primary_payer": True},
            )

            for email in (
                "deputy@siayahigh.ac.ke",
                "teacher@siayahigh.ac.ke",
            ):
                ClassStaffAssignment.objects.update_or_create(
                    school=school,
                    user=users[email],
                    school_class=form1,
                    academic_year=ay,
                    defaults={"is_active": True},
                )

        self.stdout.write(self.style.SUCCESS("SFMS demo data seeded successfully."))
        self.stdout.write(f"Demo login password: {demo_password}")
        for email, _, _, role, is_platform_admin in demo_accounts:
            role_label = "Platform Administrator" if is_platform_admin else role.label
            self.stdout.write(f"  {email} - {role_label}")
