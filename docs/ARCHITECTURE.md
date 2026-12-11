# SFMS Architecture

SFMS is organized as a **modular monolith** in `backend/apps/`:
- `tenants` — `UUIDModel`, `TenantAwareModel`, `TenantAwareManager`, `TenantContextMiddleware`, RBAC permissions, PostgreSQL RLS SQL helpers.
- `accounts` — Custom UUID `User` model, JWT authentication, `/accounts/me/` profile + verified memberships.
- `schools` — `School`, `SchoolMembership`, school registration & RBAC roles.
- `audit` — Append-only, immutable `AuditLog`.
- `academics` — `AcademicYear`, `Term`, `Department`, `SchoolClass`, `Stream`.
- `students` — `Student`, `Guardian`, `StudentGuardian`, historical `StudentEnrollment`, CSV bulk import.
- `fees` — `FeeCategory`, `FeeStructure`, `StudentInvoice`, `InvoiceLine`, `FeeAdjustment`, authoritative balance service.
- `payments` — `Payment`, `PaymentAllocation`, `PaymentReversal`, `Receipt`.
- `integrations` — Safaricom Daraja M-Pesa STK Push & idempotent server-side callback handler.
- `accounting` — Chart of Accounts, `FinancialYear`, `AccountingPeriod`, `JournalEntry`, `JournalLine`, `BankAccount`, `BankTransaction`, `BankReconciliation`.
- `suppliers` — `Supplier`, `SupplierInvoice`.
- `approvals` — `ApprovalRule`, `ApprovalRecord` (maker-checker enforcement).
- `expenses` — `ExpenseCategory`, `ExpenseRequest`, `ExpensePayment`.
- `budgets` — `Budget`, `BudgetLine`, `BudgetRevision`, utilization & variance.
- `reporting` — Dashboard KPIs, Income Statement, Balance Sheet, Trial Balance CSV/XLSX/PDF exports.
- `notifications` — `NotificationLog` & tenant-aware Celery dispatch.
- `subscriptions` — `SubscriptionPlan`, `SchoolSubscription`, `SubscriptionInvoice`.
