import csv
from decimal import Decimal
import io

from django.db.models import Sum
from django.http import HttpResponse
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounting.models import AccountType, JournalLine, JournalStatus
from apps.accounting.services import compute_trial_balance
from apps.budgets.models import Budget
from apps.expenses.models import ExpenseRequest, ExpenseStatus
from apps.fees.models import InvoiceStatus, StudentInvoice
from apps.payments.models import Payment, PaymentStatus
from apps.schools.models import SchoolRole
from apps.tenants.permissions import has_school_role

REPORT_ROLES = (
    SchoolRole.SCHOOL_ADMIN,
    SchoolRole.PRINCIPAL,
    SchoolRole.BURSAR,
    SchoolRole.ACCOUNTANT,
    SchoolRole.AUDITOR,
)


class SchoolDashboardKPIView(APIView):
    """Authoritative backend KPIs for the School & Finance dashboards."""

    permission_classes = [has_school_role(*REPORT_ROLES)]

    def get(self, request):
        school = request.active_school
        total_invoiced = (
            StudentInvoice.objects.exclude(status=InvoiceStatus.VOIDED).aggregate(
                total=Sum("total_amount")
            )["total"]
            or Decimal("0.0000")
        )
        total_collected = (
            Payment.objects.filter(status=PaymentStatus.VERIFIED).aggregate(
                total=Sum("amount")
            )["total"]
            or Decimal("0.0000")
        )
        total_expenditure = (
            ExpenseRequest.objects.filter(
                status__in=[ExpenseStatus.APPROVED, ExpenseStatus.PAID]
            ).aggregate(total=Sum("amount"))["total"]
            or Decimal("0.0000")
        )
        recent_payments = list(
            Payment.objects.filter(status=PaymentStatus.VERIFIED)
            .order_by("-payment_date")[:5]
            .values("id", "channel", "amount", "external_reference", "payment_date")
        )
        return Response(
            {
                "school_id": str(school.id),
                "currency": school.currency,
                "total_fees_invoiced": str(total_invoiced),
                "total_fees_collected": str(total_collected),
                "outstanding_balances": str(total_invoiced - total_collected),
                "total_expenditure": str(total_expenditure),
                "recent_transactions": recent_payments,
            }
        )


class GeneralLedgerView(APIView):
    permission_classes = [has_school_role(*REPORT_ROLES)]

    def get(self, request):
        account_id = request.query_params.get("account_id")
        qs = (
            JournalLine.objects.select_related("journal_entry", "account")
            .filter(journal_entry__status__in=[JournalStatus.POSTED, JournalStatus.REVERSED])
            .order_by("journal_entry__entry_date", "journal_entry__reference")
        )
        if account_id:
            qs = qs.filter(account_id=account_id)
        rows = [
            {
                "entry_date": str(line.journal_entry.entry_date),
                "reference": line.journal_entry.reference,
                "account_code": line.account.code,
                "account_name": line.account.name,
                "description": line.description or line.journal_entry.description,
                "debit": str(line.debit),
                "credit": str(line.credit),
            }
            for line in qs[:500]
        ]
        return Response({"rows": rows})


class IncomeStatementView(APIView):
    permission_classes = [has_school_role(*REPORT_ROLES)]

    def get(self, request):
        lines = JournalLine.objects.filter(
            journal_entry__status__in=[JournalStatus.POSTED, JournalStatus.REVERSED],
            account__account_type__in=[AccountType.INCOME, AccountType.EXPENSE],
        )
        income_total = Decimal("0.0000")
        expense_total = Decimal("0.0000")
        for row in lines.values("account__account_type").annotate(
            d=Sum("debit"), c=Sum("credit")
        ):
            d = row["d"] or Decimal("0.0000")
            c = row["c"] or Decimal("0.0000")
            if row["account__account_type"] == AccountType.INCOME:
                income_total += c - d
            else:
                expense_total += d - c

        return Response(
            {
                "total_income": str(income_total),
                "total_expenses": str(expense_total),
                "net_surplus_or_deficit": str(income_total - expense_total),
            }
        )


class BalanceSheetView(APIView):
    permission_classes = [has_school_role(*REPORT_ROLES)]

    def get(self, request):
        lines = JournalLine.objects.filter(
            journal_entry__status__in=[JournalStatus.POSTED, JournalStatus.REVERSED],
            account__account_type__in=[
                AccountType.ASSET,
                AccountType.LIABILITY,
                AccountType.EQUITY,
            ],
        )
        assets = Decimal("0.0000")
        liabilities = Decimal("0.0000")
        equity = Decimal("0.0000")
        for row in lines.values("account__account_type").annotate(
            d=Sum("debit"), c=Sum("credit")
        ):
            d = row["d"] or Decimal("0.0000")
            c = row["c"] or Decimal("0.0000")
            atype = row["account__account_type"]
            if atype == AccountType.ASSET:
                assets += d - c
            elif atype == AccountType.LIABILITY:
                liabilities += c - d
            elif atype == AccountType.EQUITY:
                equity += c - d

        return Response(
            {
                "total_assets": str(assets),
                "total_liabilities": str(liabilities),
                "total_equity": str(equity),
                "liabilities_plus_equity": str(liabilities + equity),
            }
        )


class CashFlowStatementView(APIView):
    permission_classes = [has_school_role(*REPORT_ROLES)]

    def get(self, request):
        cash_inflows = (
            Payment.objects.filter(status=PaymentStatus.VERIFIED).aggregate(
                total=Sum("amount")
            )["total"]
            or Decimal("0.0000")
        )
        cash_outflows = (
            ExpenseRequest.objects.filter(status=ExpenseStatus.PAID).aggregate(
                total=Sum("amount")
            )["total"]
            or Decimal("0.0000")
        )
        return Response(
            {
                "operating_cash_inflows": str(cash_inflows),
                "operating_cash_outflows": str(cash_outflows),
                "net_cash_flow": str(cash_inflows - cash_outflows),
            }
        )


class FeeCollectionReportView(APIView):
    permission_classes = [has_school_role(*REPORT_ROLES)]

    def get(self, request):
        by_channel = list(
            Payment.objects.filter(status=PaymentStatus.VERIFIED)
            .values("channel")
            .annotate(total=Sum("amount"))
            .order_by("channel")
        )
        for row in by_channel:
            row["total"] = str(row["total"] or Decimal("0.0000"))
        return Response({"by_channel": by_channel})


class ExpenditureReportView(APIView):
    permission_classes = [has_school_role(*REPORT_ROLES)]

    def get(self, request):
        by_category = list(
            ExpenseRequest.objects.filter(
                status__in=[ExpenseStatus.APPROVED, ExpenseStatus.PAID]
            )
            .values("category__code", "category__name")
            .annotate(total=Sum("amount"))
            .order_by("category__code")
        )
        for row in by_category:
            row["total"] = str(row["total"] or Decimal("0.0000"))
        return Response({"by_category": by_category})


class BudgetPerformanceReportView(APIView):
    permission_classes = [has_school_role(*REPORT_ROLES)]

    def get(self, request):
        budgets = Budget.objects.prefetch_related("lines__category").all()
        summary = []
        for b in budgets:
            planned = sum((l.planned_amount for l in b.lines.all()), Decimal("0.0000"))
            summary.append(
                {
                    "budget_id": str(b.id),
                    "name": b.name,
                    "status": b.status,
                    "total_planned": str(planned),
                }
            )
        return Response({"budgets": summary})


class TrialBalanceExportView(APIView):
    permission_classes = [has_school_role(*REPORT_ROLES)]

    def get(self, request):
        fmt = request.query_params.get("export_format", "csv").lower()
        tb = compute_trial_balance(school=request.active_school)

        if fmt == "xlsx":
            import openpyxl

            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Trial Balance"
            ws.append(["Account Code", "Account Name", "Type", "Total Debit", "Total Credit"])
            for r in tb["rows"]:
                ws.append(
                    [
                        r["account_code"],
                        r["account_name"],
                        r["account_type"],
                        r["total_debit"],
                        r["total_credit"],
                    ]
                )
            buf = io.BytesIO()
            wb.save(buf)
            buf.seek(0)
            resp = HttpResponse(
                buf.getvalue(),
                content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
            resp["Content-Disposition"] = 'attachment; filename="trial_balance.xlsx"'
            return resp

        if fmt == "pdf":
            from reportlab.lib.pagesizes import A4
            from reportlab.pdfgen import canvas

            buf = io.BytesIO()
            pdf = canvas.Canvas(buf, pagesize=A4)
            pdf.setFont("Helvetica-Bold", 12)
            pdf.drawString(40, 800, f"Trial Balance - {request.active_school.name}")
            pdf.setFont("Helvetica", 9)
            y = 775
            for r in tb["rows"]:
                pdf.drawString(
                    40,
                    y,
                    f"{r['account_code']} | {r['account_name']} | Dr: {r['total_debit']} | Cr: {r['total_credit']}",
                )
                y -= 16
                if y < 60:
                    pdf.showPage()
                    y = 800
            pdf.save()
            buf.seek(0)
            resp = HttpResponse(buf.getvalue(), content_type="application/pdf")
            resp["Content-Disposition"] = 'attachment; filename="trial_balance.pdf"'
            return resp

        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["Account Code", "Account Name", "Type", "Total Debit", "Total Credit"])
        for r in tb["rows"]:
            writer.writerow(
                [
                    r["account_code"],
                    r["account_name"],
                    r["account_type"],
                    r["total_debit"],
                    r["total_credit"],
                ]
            )
        resp = HttpResponse(buf.getvalue(), content_type="text/csv")
        resp["Content-Disposition"] = 'attachment; filename="trial_balance.csv"'
        return resp
