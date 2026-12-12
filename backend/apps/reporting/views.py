import csv
from decimal import Decimal
import io

from django.db.models import Count, F, Sum
from django.db.models.functions import TruncMonth
from django.http import HttpResponse
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounting.models import AccountType, AccountingPeriod, JournalLine, JournalStatus
from apps.accounting.services import compute_trial_balance
from apps.academics.models import AcademicYear, ClassStaffAssignment, SchoolClass
from apps.audit.models import AuditLog
from apps.accounts.models import User
from apps.budgets.models import Budget
from apps.expenses.models import ExpenseRequest, ExpenseStatus
from apps.fees.models import InvoiceStatus, StudentInvoice
from apps.payments.models import Payment, PaymentAllocation, PaymentStatus
from apps.schools.models import School, SchoolMembership
from apps.students.models import Student
from apps.subscriptions.models import SchoolSubscription, SubscriptionStatus
from apps.tenants.permissions import (
    HasRoleDashboardPermission,
    has_platform_permission,
    has_school_permission,
)


class SchoolDashboardKPIView(APIView):
    """Returns real, school-scoped metrics for the authenticated membership's role."""

    permission_classes = [HasRoleDashboardPermission]
    dashboard_key = None

    def get_permissions(self):
        self.dashboard_key = self.kwargs.get("dashboard_key")
        return super().get_permissions()

    def get(self, request, dashboard_key=None):
        school = request.active_school
        membership = request.active_membership
        role = membership.role_definition
        key = role.dashboard_key if role and role.is_active else None
        if key is None or (
            dashboard_key is not None and dashboard_key != key
        ):
            return Response({"detail": "You are not authorized to view this dashboard."}, status=403)

        def money(queryset, field):
            return queryset.aggregate(total=Sum(field))["total"] or Decimal("0.0000")

        active_students = Student.objects.filter(status="ACTIVE")
        invoices = StudentInvoice.objects.exclude(status=InvoiceStatus.VOIDED)
        payments = Payment.objects.filter(status=PaymentStatus.VERIFIED)
        approved_expenses = ExpenseRequest.objects.filter(
            status__in=[ExpenseStatus.APPROVED, ExpenseStatus.PAID]
        )
        metrics = []
        recent_activity = []
        alerts = []
        charts = []

        def monthly_amount_chart(queryset, date_field, value_field, title, series_name):
            rows = list(
                queryset.annotate(month=TruncMonth(date_field))
                .values("month")
                .annotate(total=Sum(value_field))
                .order_by("month")
            )
            return [
                {
                    "title": title,
                    "series": [
                        {
                            "name": series_name,
                            "data": [
                                {
                                    "label": row["month"].strftime("%b %Y"),
                                    "value": str(row["total"] or Decimal("0.0000")),
                                }
                                for row in rows
                            ],
                        }
                    ],
                }
            ]

        def students_by_class_chart(queryset):
            return [
                {
                    "title": "Students by class",
                    "series": [
                        {
                            "name": "Students",
                            "data": list(
                                queryset.values("current_class__name")
                                .annotate(total=Count("id"))
                                .order_by("current_class__name")
                                .values(label=F("current_class__name"), value=F("total"))
                            ),
                        }
                    ],
                }
            ]

        if key in {"principal", "bursar"}:
            charts = monthly_amount_chart(
                payments, "payment_date", "amount", "Verified payments by month", "Payments"
            )
            invoiced = money(invoices, "total_amount")
            collected = money(payments, "amount")
            metrics = [
                {"label": "Active students", "value": str(active_students.count())},
                {"label": "Fees invoiced", "value": str(invoiced), "currency": school.currency},
                {"label": "Payments collected", "value": str(collected), "currency": school.currency},
                {"label": "Outstanding", "value": str(invoiced - collected), "currency": school.currency},
            ]
            if key == "principal":
                allocated_total = money(
                    PaymentAllocation.objects.filter(payment__status=PaymentStatus.VERIFIED),
                    "amount",
                )
                metrics.extend(
                    [
                        {
                            "label": "Approved expenditure",
                            "value": str(money(approved_expenses, "amount")),
                            "currency": school.currency,
                        },
                        {
                            "label": "Budgets",
                            "value": str(Budget.objects.count()),
                        },
                        {
                            "label": "Unallocated payments",
                            "value": str(collected - allocated_total),
                            "currency": school.currency,
                        },
                    ]
                )
                recent_activity = list(
                    payments.order_by("-payment_date")
                    .values("external_reference", "amount", "channel", "payment_date")[:10]
                )
                alerts = [
                    {
                        "label": "Expenses awaiting decision",
                        "count": ExpenseRequest.objects.filter(status=ExpenseStatus.SUBMITTED).count(),
                    }
                ]
            else:
                metrics.extend(
                    [
                        {
                            "label": "Unallocated payments",
                            "value": str(
                                money(payments, "amount")
                                - money(
                                    PaymentAllocation.objects.filter(
                                        payment__status=PaymentStatus.VERIFIED
                                    ),
                                    "amount",
                                )
                            ),
                            "currency": school.currency,
                        },
                        {
                            "label": "Invoices requiring attention",
                            "value": str(invoices.filter(status=InvoiceStatus.ISSUED).count()),
                        },
                    ]
                )
        elif key == "deputy":
            assignments = ClassStaffAssignment.objects.filter(
                user=request.user, school=school, is_active=True
            )
            assigned_ids = assignments.values_list("school_class_id", flat=True)
            metrics = [
                {"label": "Assigned classes", "value": str(assignments.count())},
                {"label": "Students in assigned classes", "value": str(active_students.filter(current_class_id__in=assigned_ids).count())},
                {"label": "Current academic years", "value": str(AcademicYear.objects.filter(is_current=True).count())},
            ]
            recent_activity = list(
                active_students.filter(current_class_id__in=assigned_ids)
                .order_by("admission_number")
                .values("admission_number", "first_name", "last_name", "current_class__name")[:10]
            )
            if "dashboard.finance.summary.view" in request.rbac_permissions:
                charts = monthly_amount_chart(
                    payments,
                    "payment_date",
                    "amount",
                    "School payment summary by month",
                    "Payments",
                )
                deputy_invoices = invoices
                deputy_payments = payments
                total_invoiced = money(deputy_invoices, "total_amount")
                total_collected = money(deputy_payments, "amount")
                metrics.extend(
                    [
                        {"label": "Fees invoiced", "value": str(total_invoiced), "currency": school.currency},
                        {"label": "Payments collected", "value": str(total_collected), "currency": school.currency},
                    ]
                )
            else:
                charts = students_by_class_chart(
                    active_students.filter(current_class_id__in=assigned_ids)
                )
        elif key == "accountant":
            journal_totals = (
                JournalLine.objects.filter(
                    journal_entry__status__in=[JournalStatus.POSTED, JournalStatus.REVERSED]
                )
                .annotate(month=TruncMonth("journal_entry__entry_date"))
                .values("month")
                .annotate(total=Sum("debit"))
                .order_by("month")
            )
            charts = [
                {
                    "title": "Posted journal debits by month",
                    "series": [
                        {
                            "name": "Debits",
                            "data": [
                                {"label": row["month"].strftime("%b %Y"), "value": str(row["total"])}
                                for row in journal_totals
                            ],
                        }
                    ],
                }
            ]
            trial_balance = compute_trial_balance(school=school)
            metrics = [
                {"label": "Posted journal lines", "value": str(JournalLine.objects.filter(journal_entry__status__in=[JournalStatus.POSTED, JournalStatus.REVERSED]).count())},
                {"label": "Open periods", "value": str(AccountingPeriod.objects.filter(status="OPEN").count())},
                {"label": "Trial balance", "value": "Balanced" if trial_balance["is_balanced"] else "Out of balance"},
                {"label": "Debits", "value": trial_balance["total_debits"], "currency": school.currency},
                {"label": "Credits", "value": trial_balance["total_credits"], "currency": school.currency},
            ]
        elif key == "finance_assistant":
            own_payments = payments.filter(recorded_by=request.user)
            charts = monthly_amount_chart(
                own_payments,
                "payment_date",
                "amount",
                "My recorded payments by month",
                "Payments",
            )
            metrics = [
                {"label": "Payments recorded", "value": str(own_payments.count())},
                {"label": "Collected", "value": str(money(own_payments, "amount")), "currency": school.currency},
                {"label": "Active students", "value": str(active_students.count())},
            ]
            recent_activity = list(
                own_payments.order_by("-payment_date")
                .values("external_reference", "amount", "channel", "payment_date")[:10]
            )
        elif key == "teacher":
            assignments = ClassStaffAssignment.objects.filter(
                user=request.user, school=school, is_active=True
            )
            assigned_ids = assignments.values_list("school_class_id", flat=True)
            assigned_students = active_students.filter(current_class_id__in=assigned_ids)
            metrics = [
                {"label": "Assigned classes", "value": str(assignments.count())},
                {"label": "Assigned students", "value": str(assigned_students.count())},
                {"label": "Current academic years", "value": str(AcademicYear.objects.filter(is_current=True).count())},
            ]
            recent_activity = list(
                assigned_students.order_by("admission_number")
                .values("admission_number", "first_name", "last_name", "current_class__name")[:10]
            )
            charts = [
                {
                    "title": "Students by assigned class",
                    "series": [
                        {
                            "name": "Students",
                            "data": list(
                                assigned_students.values("current_class__name")
                                .annotate(total=Count("id"))
                                .order_by("current_class__name")
                                .values(label=F("current_class__name"), value=F("total"))
                            ),
                        }
                    ],
                }
            ]
        elif key == "parent":
            linked_students = Student.objects.filter(
                guardian_links__guardian__user=request.user
            ).distinct()
            linked_ids = linked_students.values_list("id", flat=True)
            parent_invoices = invoices.filter(student_id__in=linked_ids)
            parent_payments = payments.filter(student_id__in=linked_ids)
            invoiced = money(parent_invoices, "total_amount")
            collected = money(parent_payments, "amount")
            metrics = [
                {"label": "Linked students", "value": str(linked_students.count())},
                {"label": "Fees invoiced", "value": str(invoiced), "currency": school.currency},
                {"label": "Payments", "value": str(collected), "currency": school.currency},
                {"label": "Outstanding", "value": str(invoiced - collected), "currency": school.currency},
            ]
            recent_activity = list(
                parent_payments.order_by("-payment_date")
                .values("external_reference", "amount", "payment_date", "student__admission_number")[:10]
            )
            charts = monthly_amount_chart(
                parent_payments,
                "payment_date",
                "amount",
                "Linked students' payments by month",
                "Payments",
            )
        elif key == "school_admin":
            charts = students_by_class_chart(active_students)
            metrics = [
                {"label": "Active students", "value": str(active_students.count())},
                {"label": "School memberships", "value": str(SchoolMembership.objects.filter(school=school, is_active=True).count())},
                {"label": "Classes", "value": str(SchoolClass.objects.count())},
                {"label": "Academic years", "value": str(AcademicYear.objects.count())},
            ]
        elif key == "auditor":
            audit_events = (
                AuditLog.objects.filter(school=school)
                .annotate(month=TruncMonth("created_at"))
                .values("month")
                .annotate(total=Count("id"))
                .order_by("month")
            )
            charts = [
                {
                    "title": "Audit events by month",
                    "series": [
                        {
                            "name": "Events",
                            "data": [
                                {"label": row["month"].strftime("%b %Y"), "value": row["total"]}
                                for row in audit_events
                            ],
                        }
                    ],
                }
            ]
            metrics = [
                {"label": "Audit events", "value": str(AuditLog.objects.filter(school=school).count())},
                {"label": "Posted journals", "value": str(JournalLine.objects.filter(journal_entry__status__in=[JournalStatus.POSTED, JournalStatus.REVERSED]).count())},
                {"label": "Verified payments", "value": str(payments.count())},
                {"label": "Expenses", "value": str(approved_expenses.count())},
            ]
            recent_activity = list(
                AuditLog.objects.filter(school=school)
                .order_by("-created_at")
                .values("action", "resource_type", "resource_id", "created_at")[:10]
            )
        else:
            return Response({"detail": "No dashboard is configured for this role."}, status=403)

        return Response(
            {
                "school_id": str(school.id),
                "school_name": school.name,
                "currency": school.currency,
                "role": role.code,
                "dashboard_key": key,
                "metrics": metrics,
                "recent_activity": recent_activity,
                "alerts": alerts,
                "charts": charts,
            }
        )


class PlatformDashboardView(APIView):
    permission_classes = [has_platform_permission("platform.usage.view")]

    def get(self, request):
        return Response(
            {
                "dashboard_key": "platform",
                "metrics": [
                    {"label": "Registered schools", "value": str(School.objects.count())},
                    {
                        "label": "Active subscriptions",
                        "value": str(
                            SchoolSubscription.objects.filter(status=SubscriptionStatus.ACTIVE).count()
                        ),
                    },
                    {"label": "Platform users", "value": str(User.objects.filter(is_active=True).count())},
                ],
            }
        )


class GeneralLedgerView(APIView):
    permission_classes = [has_school_permission("reports.financial.view")]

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
    permission_classes = [has_school_permission("reports.financial.view")]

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
    permission_classes = [has_school_permission("reports.financial.view")]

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
    permission_classes = [has_school_permission("reports.financial.view")]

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
    permission_classes = [has_school_permission("reports.financial.view")]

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
    permission_classes = [has_school_permission("reports.financial.view")]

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
    permission_classes = [has_school_permission("reports.financial.view")]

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
    permission_classes = [has_school_permission("reports.financial.view")]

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
