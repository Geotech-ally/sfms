from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Iterable, Optional

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.accounting.models import (
    Account,
    AccountingPeriod,
    JournalEntry,
    JournalLine,
    JournalStatus,
    PeriodStatus,
)
from apps.audit.services import record_audit_event


class AccountingError(Exception):
    """Raised when a double-entry accounting rule or period control is violated."""


@dataclass(frozen=True)
class JournalLineInput:
    account: Account
    debit: Decimal = Decimal("0.0000")
    credit: Decimal = Decimal("0.0000")
    description: str = ""


def validate_balanced_lines(lines: Iterable[JournalLineInput]) -> tuple[Decimal, Decimal]:
    line_list = list(lines)
    if len(line_list) < 2:
        raise AccountingError("A journal entry must contain at least two lines.")

    total_debits = Decimal("0.0000")
    total_credits = Decimal("0.0000")
    for line in line_list:
        if not isinstance(line.debit, Decimal) or not isinstance(line.credit, Decimal):
            raise AccountingError("Monetary amounts must use Decimal, never floating-point.")
        if line.debit < 0 or line.credit < 0:
            raise AccountingError("Debit and credit amounts cannot be negative.")
        if line.debit > 0 and line.credit > 0:
            raise AccountingError("A single journal line cannot have both debit and credit > 0.")
        if line.debit == 0 and line.credit == 0:
            raise AccountingError("A journal line must have a non-zero debit or credit.")
        total_debits += line.debit
        total_credits += line.credit

    if total_debits != total_credits:
        raise AccountingError(
            f"Unbalanced journal entry: total debits ({total_debits}) != total credits ({total_credits})."
        )
    return total_debits, total_credits


@transaction.atomic
def create_and_post_journal(
    *,
    school,
    period: AccountingPeriod,
    reference: str,
    entry_date: date,
    description: str,
    lines: list[JournalLineInput],
    actor,
    source_type: str = "",
    source_id: str = "",
    idempotency_key: Optional[str] = None,
    allow_closed_period_adjustment: bool = False,
) -> JournalEntry:
    if idempotency_key:
        existing = JournalEntry.unscoped_objects.filter(
            school=school, idempotency_key=idempotency_key
        ).first()
        if existing is not None:
            return existing

    if period.school_id != school.id:
        raise AccountingError("Accounting period does not belong to the active school.")
    if period.status != PeriodStatus.OPEN and not allow_closed_period_adjustment:
        raise AccountingError(f"Accounting period '{period.name}' is closed for ordinary postings.")
    if not (period.start_date <= entry_date <= period.end_date):
        raise AccountingError("Entry date falls outside the selected accounting period.")

    for line in lines:
        if line.account.school_id != school.id:
            raise AccountingError("Journal line account does not belong to the active school.")
        if not line.account.is_active:
            raise AccountingError(f"Account '{line.account.code}' is inactive.")

    total_debits, _ = validate_balanced_lines(lines)

    entry = JournalEntry.objects.create(
        school=school,
        period=period,
        reference=reference,
        entry_date=entry_date,
        description=description,
        status=JournalStatus.POSTED,
        source_type=source_type,
        source_id=source_id,
        idempotency_key=idempotency_key,
        is_adjustment=allow_closed_period_adjustment,
        created_by=actor,
        posted_by=actor,
        posted_at=timezone.now(),
    )

    JournalLine.objects.bulk_create(
        [
            JournalLine(
                school=school,
                journal_entry=entry,
                account=line.account,
                description=line.description,
                debit=line.debit,
                credit=line.credit,
            )
            for line in lines
        ]
    )

    record_audit_event(
        actor=actor,
        school=school,
        action="JOURNAL_POSTED",
        resource_type="JournalEntry",
        resource_id=str(entry.id),
        metadata={"reference": reference, "total": str(total_debits)},
    )
    return entry


@transaction.atomic
def reverse_journal_entry(
    *,
    school,
    original_entry: JournalEntry,
    reversal_reference: str,
    reversal_date: date,
    period: AccountingPeriod,
    actor,
    reason: str,
) -> JournalEntry:
    locked = (
        JournalEntry.unscoped_objects.select_for_update()
        .filter(id=original_entry.id, school=school)
        .first()
    )
    if locked is None:
        raise AccountingError("Journal entry not found for active school.")
    if locked.status != JournalStatus.POSTED:
        raise AccountingError("Only POSTED journal entries can be reversed.")

    mirror_lines = [
        JournalLineInput(
            account=line.account,
            debit=line.credit,
            credit=line.debit,
            description=f"Reversal: {line.description}",
        )
        for line in locked.lines.select_related("account").all()
    ]

    reversal = create_and_post_journal(
        school=school,
        period=period,
        reference=reversal_reference,
        entry_date=reversal_date,
        description=f"Reversal of {locked.reference}: {reason}",
        lines=mirror_lines,
        actor=actor,
        source_type="JournalReversal",
        source_id=str(locked.id),
    )

    locked.status = JournalStatus.REVERSED
    locked.reversed_entry = reversal
    locked.save(update_fields=["status", "reversed_entry", "updated_at"])

    record_audit_event(
        actor=actor,
        school=school,
        action="JOURNAL_REVERSED",
        resource_type="JournalEntry",
        resource_id=str(locked.id),
        metadata={"reversal_id": str(reversal.id), "reason": reason},
    )
    return reversal


def compute_trial_balance(*, school, period: Optional[AccountingPeriod] = None) -> dict:
    qs = JournalLine.unscoped_objects.filter(
        school=school,
        journal_entry__status__in=[JournalStatus.POSTED, JournalStatus.REVERSED],
    )
    if period is not None:
        qs = qs.filter(journal_entry__period=period)

    rows = (
        qs.values("account_id", "account__code", "account__name", "account__account_type")
        .annotate(total_debit=Sum("debit"), total_credit=Sum("credit"))
        .order_by("account__code")
    )

    result_rows = []
    grand_debit = Decimal("0.0000")
    grand_credit = Decimal("0.0000")
    for row in rows:
        d = row["total_debit"] or Decimal("0.0000")
        c = row["total_credit"] or Decimal("0.0000")
        grand_debit += d
        grand_credit += c
        result_rows.append(
            {
                "account_id": str(row["account_id"]),
                "account_code": row["account__code"],
                "account_name": row["account__name"],
                "account_type": row["account__account_type"],
                "total_debit": str(d),
                "total_credit": str(c),
                "net_balance": str(d - c),
            }
        )

    return {
        "rows": result_rows,
        "total_debits": str(grand_debit),
        "total_credits": str(grand_credit),
        "is_balanced": grand_debit == grand_credit,
    }
