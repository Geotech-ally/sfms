from datetime import date
from decimal import Decimal
import pytest

from apps.accounting.models import (
    Account,
    AccountingPeriod,
    AccountType,
    FinancialYear,
    PeriodStatus,
)
from apps.accounting.services import (
    AccountingError,
    JournalLineInput,
    compute_trial_balance,
    create_and_post_journal,
    reverse_journal_entry,
)
from apps.accounts.models import User
from apps.schools.models import School, SchoolStatus


@pytest.mark.django_db
class TestDoubleEntryAccounting:
    def setup_method(self):
        self.school = School.objects.create(
            name="Bondo Girls Secondary",
            code="BONDO001",
            email="bursar@bondogirls.ac.ke",
            status=SchoolStatus.ACTIVE,
        )
        self.user = User.objects.create_user(
            email="accountant@bondogirls.ac.ke",
            password="StrongPassword!1234",
            full_name="Peter Ochieng",
        )
        self.fy = FinancialYear.objects.create(
            school=self.school,
            name="FY 2026",
            start_date=date(2026, 1, 1),
            end_date=date(2026, 12, 31),
        )
        self.period = AccountingPeriod.objects.create(
            school=self.school,
            financial_year=self.fy,
            name="Term 1 2026",
            start_date=date(2026, 1, 1),
            end_date=date(2026, 4, 30),
        )
        self.bank = Account.objects.create(
            school=self.school, code="1010", name="KCB Tuition Account", account_type=AccountType.ASSET
        )
        self.tuition_income = Account.objects.create(
            school=self.school, code="4010", name="Tuition Fees Income", account_type=AccountType.INCOME
        )

    def test_unbalanced_journal_is_rejected(self):
        with pytest.raises(AccountingError, match="Unbalanced"):
            create_and_post_journal(
                school=self.school,
                period=self.period,
                reference="JRN-001",
                entry_date=date(2026, 2, 10),
                description="Unbalanced test",
                lines=[
                    JournalLineInput(account=self.bank, debit=Decimal("10000.00")),
                    JournalLineInput(account=self.tuition_income, credit=Decimal("9500.00")),
                ],
                actor=self.user,
            )

    def test_balanced_journal_and_reversal_reconcile_to_zero(self):
        entry = create_and_post_journal(
            school=self.school,
            period=self.period,
            reference="JRN-002",
            entry_date=date(2026, 2, 10),
            description="Tuition collection",
            lines=[
                JournalLineInput(account=self.bank, debit=Decimal("25000.00")),
                JournalLineInput(account=self.tuition_income, credit=Decimal("25000.00")),
            ],
            actor=self.user,
            idempotency_key="fee-pay-002",
        )
        # Idempotency check returns same entry
        duplicate = create_and_post_journal(
            school=self.school,
            period=self.period,
            reference="JRN-002-DUP",
            entry_date=date(2026, 2, 10),
            description="Duplicate",
            lines=[
                JournalLineInput(account=self.bank, debit=Decimal("25000.00")),
                JournalLineInput(account=self.tuition_income, credit=Decimal("25000.00")),
            ],
            actor=self.user,
            idempotency_key="fee-pay-002",
        )
        assert duplicate.id == entry.id

        reverse_journal_entry(
            school=self.school,
            original_entry=entry,
            reversal_reference="JRN-002-REV",
            reversal_date=date(2026, 2, 11),
            period=self.period,
            actor=self.user,
            reason="Entered in error",
        )
        tb = compute_trial_balance(school=self.school, period=self.period)
        assert tb["is_balanced"] is True
        assert Decimal(tb["total_debits"]) == Decimal(tb["total_credits"])

    def test_closed_period_rejects_ordinary_posting(self):
        self.period.status = PeriodStatus.CLOSED
        self.period.save()
        with pytest.raises(AccountingError, match="closed"):
            create_and_post_journal(
                school=self.school,
                period=self.period,
                reference="JRN-003",
                entry_date=date(2026, 2, 10),
                description="Closed period attempt",
                lines=[
                    JournalLineInput(account=self.bank, debit=Decimal("1000.00")),
                    JournalLineInput(account=self.tuition_income, credit=Decimal("1000.00")),
                ],
                actor=self.user,
            )
