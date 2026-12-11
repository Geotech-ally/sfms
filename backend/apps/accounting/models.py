from decimal import Decimal

from django.conf import settings
from django.db import models

from apps.tenants.models import TenantAwareModel


class AccountType(models.TextChoices):
    ASSET = "ASSET", "Asset"
    LIABILITY = "LIABILITY", "Liability"
    EQUITY = "EQUITY", "Equity / Accumulated Funds"
    INCOME = "INCOME", "Income"
    EXPENSE = "EXPENSE", "Expense"


class Account(TenantAwareModel):
    code = models.CharField(max_length=32)
    name = models.CharField(max_length=160)
    account_type = models.CharField(max_length=16, choices=AccountType.choices, db_index=True)
    parent = models.ForeignKey(
        "self", on_delete=models.PROTECT, null=True, blank=True, related_name="children"
    )
    is_active = models.BooleanField(default=True)
    is_system = models.BooleanField(default=False)

    class Meta:
        db_table = "accounts"
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(fields=["school", "code"], name="uq_account_school_code"),
        ]

    def __str__(self) -> str:
        return f"{self.code} - {self.name}"


class PeriodStatus(models.TextChoices):
    OPEN = "OPEN", "Open"
    CLOSED = "CLOSED", "Closed"


class FinancialYear(TenantAwareModel):
    name = models.CharField(max_length=32)
    start_date = models.DateField()
    end_date = models.DateField()
    is_closed = models.BooleanField(default=False)

    class Meta:
        db_table = "financial_years"
        ordering = ["-start_date"]
        constraints = [
            models.UniqueConstraint(fields=["school", "name"], name="uq_fin_year_school_name"),
        ]


class AccountingPeriod(TenantAwareModel):
    financial_year = models.ForeignKey(
        FinancialYear, on_delete=models.PROTECT, related_name="periods"
    )
    name = models.CharField(max_length=64)
    start_date = models.DateField()
    end_date = models.DateField()
    status = models.CharField(
        max_length=16, choices=PeriodStatus.choices, default=PeriodStatus.OPEN, db_index=True
    )
    closed_at = models.DateTimeField(null=True, blank=True)
    closed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True
    )

    class Meta:
        db_table = "accounting_periods"
        ordering = ["start_date"]
        constraints = [
            models.UniqueConstraint(
                fields=["school", "financial_year", "name"],
                name="uq_period_school_year_name",
            ),
            models.CheckConstraint(
                condition=models.Q(end_date__gte=models.F("start_date")),
                name="chk_accounting_period_dates",
            ),
        ]


class JournalStatus(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    POSTED = "POSTED", "Posted"
    REVERSED = "REVERSED", "Reversed"


class JournalEntry(TenantAwareModel):
    reference = models.CharField(max_length=64, db_index=True)
    entry_date = models.DateField(db_index=True)
    period = models.ForeignKey(
        AccountingPeriod, on_delete=models.PROTECT, related_name="journal_entries"
    )
    description = models.CharField(max_length=500)
    status = models.CharField(
        max_length=16, choices=JournalStatus.choices, default=JournalStatus.DRAFT, db_index=True
    )
    source_type = models.CharField(max_length=64, blank=True, default="")
    source_id = models.CharField(max_length=128, blank=True, default="")
    idempotency_key = models.CharField(max_length=128, null=True, blank=True)
    is_adjustment = models.BooleanField(default=False)
    reversed_entry = models.OneToOneField(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="reversal_entry",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_journals",
    )
    posted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="posted_journals",
    )
    posted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "journal_entries"
        ordering = ["-entry_date", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["school", "reference"], name="uq_journal_school_ref"
            ),
            models.UniqueConstraint(
                fields=["school", "idempotency_key"],
                condition=models.Q(idempotency_key__isnull=False),
                name="uq_journal_school_idempotency",
            ),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            update_fields = kwargs.get("update_fields")
            allowed_reversal_fields = {"status", "reversed_entry", "updated_at"}
            current_db = (
                JournalEntry.unscoped_objects.filter(pk=self.pk)
                .values("status")
                .first()
            )
            if current_db and current_db["status"] != JournalStatus.DRAFT:
                if not (
                    update_fields
                    and set(update_fields).issubset(allowed_reversal_fields)
                    and current_db["status"] == JournalStatus.POSTED
                    and self.status == JournalStatus.REVERSED
                ):
                    raise PermissionError("Posted or reversed journal entries are immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.status != JournalStatus.DRAFT:
            raise PermissionError("Posted or reversed journal entries cannot be deleted.")
        super().delete(*args, **kwargs)


class JournalLine(TenantAwareModel):
    journal_entry = models.ForeignKey(
        JournalEntry, on_delete=models.CASCADE, related_name="lines"
    )
    account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="journal_lines")
    description = models.CharField(max_length=255, blank=True, default="")
    debit = models.DecimalField(max_digits=19, decimal_places=4, default=Decimal("0.0000"))
    credit = models.DecimalField(max_digits=19, decimal_places=4, default=Decimal("0.0000"))

    class Meta:
        db_table = "journal_lines"
        constraints = [
            models.CheckConstraint(condition=models.Q(debit__gte=0), name="chk_jl_debit_nonneg"),
            models.CheckConstraint(condition=models.Q(credit__gte=0), name="chk_jl_credit_nonneg"),
            models.CheckConstraint(
                condition=~(models.Q(debit__gt=0) & models.Q(credit__gt=0)),
                name="chk_jl_not_both_nonzero",
            ),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding and self.journal_entry.status != JournalStatus.DRAFT:
            raise PermissionError("Lines of a posted or reversed journal cannot be modified.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.journal_entry.status != JournalStatus.DRAFT:
            raise PermissionError("Lines of a posted or reversed journal cannot be deleted.")
        super().delete(*args, **kwargs)


class BankAccount(TenantAwareModel):
    name = models.CharField(max_length=160)
    bank_name = models.CharField(max_length=160)
    account_number = models.CharField(max_length=64)
    branch = models.CharField(max_length=120, blank=True, default="")
    gl_account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="bank_accounts")
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "bank_accounts"
        constraints = [
            models.UniqueConstraint(
                fields=["school", "account_number"], name="uq_bank_school_acct_num"
            ),
        ]


class BankTransaction(TenantAwareModel):
    bank_account = models.ForeignKey(
        BankAccount, on_delete=models.PROTECT, related_name="transactions"
    )
    transaction_date = models.DateField(db_index=True)
    reference = models.CharField(max_length=128, db_index=True)
    description = models.CharField(max_length=500)
    amount = models.DecimalField(max_digits=19, decimal_places=4)
    is_credit = models.BooleanField(default=True)
    is_reconciled = models.BooleanField(default=False, db_index=True)
    matched_journal_entry = models.ForeignKey(
        JournalEntry, on_delete=models.PROTECT, null=True, blank=True
    )

    class Meta:
        db_table = "bank_transactions"
        ordering = ["-transaction_date"]
        constraints = [
            models.UniqueConstraint(
                fields=["school", "bank_account", "reference"],
                name="uq_bank_tx_unique_ref",
            ),
        ]


class BankReconciliation(TenantAwareModel):
    bank_account = models.ForeignKey(
        BankAccount, on_delete=models.PROTECT, related_name="reconciliations"
    )
    statement_date = models.DateField()
    statement_closing_balance = models.DecimalField(max_digits=19, decimal_places=4)
    book_closing_balance = models.DecimalField(max_digits=19, decimal_places=4)
    difference = models.DecimalField(max_digits=19, decimal_places=4)
    reconciled_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)

    class Meta:
        db_table = "bank_reconciliations"
        ordering = ["-statement_date"]
