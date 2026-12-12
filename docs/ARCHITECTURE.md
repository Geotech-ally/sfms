# SFMS Architecture

SFMS is organized as a **modular monolith** in `backend/apps/`:
- `tenants` — `UUIDModel`, `TenantAwareModel`, `TenantAwareManager`, `TenantContextMiddleware`, RBAC permissions, PostgreSQL RLS SQL helpers.
- `accounts` — Custom UUID `User` model, JWT authentication, `/accounts/me/` profile + verified memberships.
- `schools` — `School`, `SchoolMembership`, school registration & RBAC roles.
- `rbac` — school/platform role definitions, granular permission grants, and audited secondary school-role assignments.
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

## Finance-focused roles and access

School access is permission-based and tenant-scoped. The core roles are Principal, Bursar, Accountant, Finance Assistant, School Administrator, and optional Auditor. Platform Administrator uses a separate platform permission scope and does not receive school finance access by default.

Each `SchoolMembership` retains its existing primary role; authorized administrators may assign additional active `SchoolMembershipRoleAssignment` responsibilities. The backend unions only active roles belonging to that membership's school. The primary role remains responsible for dashboard routing, while every API operation still checks its granular permission and applicable approval rule. Maker-checker decisions compare user identity, so multiple responsibilities cannot let a user approve their own expense.

Legacy teacher, deputy-principal, parent, cashier, and accounts-clerk system roles are deactivated rather than deleted. Membership history and guardian/student relationships remain. Administrators can reassign historical memberships to current roles through the audited role-management API. The parent portal remains optional legacy code and is not included in core navigation or default role creation.
