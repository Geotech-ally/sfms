from datetime import date
from decimal import Decimal
import pytest
from django.utils import timezone

from apps.accounts.models import User
from apps.approvals.models import ApprovalDecision
from apps.approvals.services import ApprovalError, process_approval_decision
from apps.payments.models import PaymentChannel
from apps.payments.services import PaymentError, record_payment_and_receipt
from apps.schools.models import School, SchoolStatus
from apps.students.models import Student


@pytest.mark.django_db
class TestPaymentsAndMakerChecker:
    def setup_method(self):
        self.school = School.objects.create(
            name="Siaya High School",
            code="SIAYA002",
            email="bursar@siayahigh.ac.ke",
            status=SchoolStatus.ACTIVE,
        )
        self.initiator = User.objects.create_user(
            email="clerk@siayahigh.ac.ke", password="StrongPassword!1234", full_name="Clerk"
        )
        self.approver = User.objects.create_user(
            email="principal@siayahigh.ac.ke", password="StrongPassword!1234", full_name="Principal"
        )
        self.student = Student.objects.create(
            school=self.school,
            admission_number="ADM-2026-001",
            first_name="Achieng",
            last_name="Ouma",
        )

    def test_duplicate_payment_reference_is_blocked(self):
        record_payment_and_receipt(
            school=self.school,
            student=self.student,
            channel=PaymentChannel.MPESA,
            amount=Decimal("15000.00"),
            payment_date=timezone.now(),
            external_reference="UAB123XYZ9",
            actor=self.initiator,
        )
        with pytest.raises(PaymentError, match="Duplicate"):
            record_payment_and_receipt(
                school=self.school,
                student=self.student,
                channel=PaymentChannel.MPESA,
                amount=Decimal("15000.00"),
                payment_date=timezone.now(),
                external_reference="UAB123XYZ9",
                actor=self.initiator,
            )

    def test_maker_checker_blocks_self_approval(self):
        with pytest.raises(ApprovalError, match="Maker-checker"):
            process_approval_decision(
                school=self.school,
                resource_type="ExpenseRequest",
                resource_id=self.student.id,
                initiator=self.initiator,
                approver=self.initiator,
                decision=ApprovalDecision.APPROVED,
            )

        record = process_approval_decision(
            school=self.school,
            resource_type="ExpenseRequest",
            resource_id=self.student.id,
            initiator=self.initiator,
            approver=self.approver,
            decision=ApprovalDecision.APPROVED,
        )
        assert record.decision == ApprovalDecision.APPROVED
