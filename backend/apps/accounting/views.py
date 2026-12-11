from datetime import date
from decimal import Decimal

from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounting.models import (
    Account,
    AccountingPeriod,
    BankAccount,
    BankReconciliation,
    BankTransaction,
    FinancialYear,
    JournalEntry,
    PeriodStatus,
)
from apps.accounting.serializers import (
    AccountSerializer,
    AccountingPeriodSerializer,
    BankAccountSerializer,
    BankReconciliationSerializer,
    BankTransactionSerializer,
    FinancialYearSerializer,
    JournalEntrySerializer,
)
from apps.accounting.services import (
    AccountingError,
    JournalLineInput,
    compute_trial_balance,
    create_and_post_journal,
    reverse_journal_entry,
)
from apps.tenants.permissions import has_school_permission


class AccountViewSet(viewsets.ModelViewSet):
    serializer_class = AccountSerializer

    def get_permissions(self):
        required = (
            "accounting.view"
            if self.action in ["list", "retrieve"]
            else "accounting.accounts.manage"
        )
        return [has_school_permission(required)()]

    def get_queryset(self):
        return Account.objects.all()

    def perform_create(self, serializer):
        serializer.save(school=self.request.active_school)


class FinancialYearViewSet(viewsets.ModelViewSet):
    serializer_class = FinancialYearSerializer
    permission_classes = [has_school_permission("accounting.period.manage")]

    def get_queryset(self):
        return FinancialYear.objects.all()

    def perform_create(self, serializer):
        serializer.save(school=self.request.active_school)


class AccountingPeriodViewSet(viewsets.ModelViewSet):
    serializer_class = AccountingPeriodSerializer

    def get_permissions(self):
        required = (
            "accounting.view"
            if self.action in ["list", "retrieve"]
            else "accounting.period.manage"
        )
        return [has_school_permission(required)()]

    def get_queryset(self):
        return AccountingPeriod.objects.select_related("financial_year").all()

    def perform_create(self, serializer):
        serializer.save(school=self.request.active_school)

    @action(detail=True, methods=["post"])
    def close(self, request, pk=None):
        period = self.get_object()
        period.status = PeriodStatus.CLOSED
        period.closed_at = timezone.now()
        period.closed_by = request.user
        period.save(update_fields=["status", "closed_at", "closed_by", "updated_at"])
        return Response(AccountingPeriodSerializer(period).data)


class JournalEntryViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = JournalEntrySerializer

    def get_permissions(self):
        required = {
            "post_journal": "accounting.journal.post",
            "reverse": "accounting.journal.reverse",
        }.get(self.action, "accounting.view")
        return [has_school_permission(required)()]

    def get_queryset(self):
        return JournalEntry.objects.prefetch_related("lines__account").all()

    @action(detail=False, methods=["post"], url_path="post")
    def post_journal(self, request):
        data = request.data
        try:
            period = AccountingPeriod.objects.get(id=data["period"])
            lines_input = [
                JournalLineInput(
                    account=Account.objects.get(id=item["account"]),
                    debit=Decimal(str(item.get("debit", "0"))),
                    credit=Decimal(str(item.get("credit", "0"))),
                    description=item.get("description", ""),
                )
                for item in data.get("lines", [])
            ]
            entry = create_and_post_journal(
                school=request.active_school,
                period=period,
                reference=data["reference"],
                entry_date=date.fromisoformat(data["entry_date"]),
                description=data["description"],
                lines=lines_input,
                actor=request.user,
                idempotency_key=data.get("idempotency_key"),
            )
        except (KeyError, ValueError, AccountingPeriod.DoesNotExist, Account.DoesNotExist, AccountingError) as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(JournalEntrySerializer(entry).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def reverse(self, request, pk=None):
        original = self.get_object()
        data = request.data
        try:
            period = AccountingPeriod.objects.get(id=data["period"])
            reversal = reverse_journal_entry(
                school=request.active_school,
                original_entry=original,
                reversal_reference=data["reference"],
                reversal_date=date.fromisoformat(data["entry_date"]),
                period=period,
                actor=request.user,
                reason=data.get("reason", "Controlled reversal"),
            )
        except (KeyError, ValueError, AccountingPeriod.DoesNotExist, AccountingError) as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(JournalEntrySerializer(reversal).data, status=status.HTTP_201_CREATED)


class TrialBalanceView(APIView):
    permission_classes = [has_school_permission("accounting.view")]

    def get(self, request):
        period_id = request.query_params.get("period_id")
        period = AccountingPeriod.objects.filter(id=period_id).first() if period_id else None
        return Response(compute_trial_balance(school=request.active_school, period=period))


class BankAccountViewSet(viewsets.ModelViewSet):
    serializer_class = BankAccountSerializer

    def get_permissions(self):
        required = (
            "accounting.view"
            if self.action in ["list", "retrieve"]
            else "bank.reconciliation.manage"
        )
        return [has_school_permission(required)()]

    def get_queryset(self):
        return BankAccount.objects.all()

    def perform_create(self, serializer):
        serializer.save(school=self.request.active_school)


class BankTransactionViewSet(viewsets.ModelViewSet):
    serializer_class = BankTransactionSerializer

    def get_permissions(self):
        required = (
            "accounting.view"
            if self.action in ["list", "retrieve"]
            else "bank.reconciliation.manage"
        )
        return [has_school_permission(required)()]

    def get_queryset(self):
        return BankTransaction.objects.all()

    def perform_create(self, serializer):
        serializer.save(school=self.request.active_school)


class BankReconciliationViewSet(viewsets.ModelViewSet):
    serializer_class = BankReconciliationSerializer
    permission_classes = [has_school_permission("bank.reconciliation.manage")]

    def get_queryset(self):
        return BankReconciliation.objects.all()

    def perform_create(self, serializer):
        serializer.save(school=self.request.active_school, reconciled_by=self.request.user)
