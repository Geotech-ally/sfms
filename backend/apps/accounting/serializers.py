from rest_framework import serializers

from apps.accounting.models import (
    Account,
    AccountingPeriod,
    BankAccount,
    BankReconciliation,
    BankTransaction,
    FinancialYear,
    JournalEntry,
    JournalLine,
)


class AccountSerializer(serializers.ModelSerializer):
    class Meta:
        model = Account
        fields = ["id", "code", "name", "account_type", "parent", "is_active", "is_system"]
        read_only_fields = ["id"]


class FinancialYearSerializer(serializers.ModelSerializer):
    class Meta:
        model = FinancialYear
        fields = ["id", "name", "start_date", "end_date", "is_closed"]
        read_only_fields = ["id"]


class AccountingPeriodSerializer(serializers.ModelSerializer):
    class Meta:
        model = AccountingPeriod
        fields = ["id", "financial_year", "name", "start_date", "end_date", "status", "closed_at"]
        read_only_fields = ["id", "status", "closed_at"]


class JournalLineSerializer(serializers.ModelSerializer):
    account_code = serializers.CharField(source="account.code", read_only=True)
    account_name = serializers.CharField(source="account.name", read_only=True)

    class Meta:
        model = JournalLine
        fields = ["id", "account", "account_code", "account_name", "description", "debit", "credit"]
        read_only_fields = ["id"]


class JournalEntrySerializer(serializers.ModelSerializer):
    lines = JournalLineSerializer(many=True, read_only=True)

    class Meta:
        model = JournalEntry
        fields = [
            "id",
            "reference",
            "entry_date",
            "period",
            "description",
            "status",
            "source_type",
            "source_id",
            "is_adjustment",
            "posted_at",
            "lines",
        ]
        read_only_fields = fields


class BankAccountSerializer(serializers.ModelSerializer):
    class Meta:
        model = BankAccount
        fields = ["id", "name", "bank_name", "account_number", "branch", "gl_account", "is_active"]
        read_only_fields = ["id"]


class BankTransactionSerializer(serializers.ModelSerializer):
    class Meta:
        model = BankTransaction
        fields = [
            "id",
            "bank_account",
            "transaction_date",
            "reference",
            "description",
            "amount",
            "is_credit",
            "is_reconciled",
            "matched_journal_entry",
        ]
        read_only_fields = ["id"]


class BankReconciliationSerializer(serializers.ModelSerializer):
    class Meta:
        model = BankReconciliation
        fields = [
            "id",
            "bank_account",
            "statement_date",
            "statement_closing_balance",
            "book_closing_balance",
            "difference",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]
