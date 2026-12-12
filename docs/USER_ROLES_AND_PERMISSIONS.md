# User Roles and Permissions

SFMS uses database-backed, school-scoped RBAC. API permissions—not frontend labels—enforce authorization. A user's school membership may include one primary role and controlled additional roles. Effective school permissions are the union of those active same-school assignments.

## Retained roles

| Role code | Default access |
| --- | --- |
| `PRINCIPAL` | Financial oversight, management/financial reports, budget monitoring, audit review, and rule-bound expense approval. |
| `BURSAR` | Fee setup, invoices, payments and allocations, receipts, expense preparation/submission, supplier management, and financial reports. |
| `ACCOUNTANT` | Chart of accounts, journals, posting, periods, bank reconciliation, and accounting reports. Journal reversal is separately permissioned. |
| `FINANCE_ASSISTANT` | Student/fee lookup, payment recording, receipts, and finance-assistant dashboard. No default expense approval or accounting access. |
| `SCHOOL_ADMIN` | School settings, users/memberships, and authorized role assignment; no default finance access. |
| `AUDITOR` | Read-only financial records/reports, payment and expense history, and audit trails. Optional role. |
| `PLATFORM_ADMIN` | Platform school, subscription, configuration, usage, and support operations; no automatic school finance access. |

## Retired from new assignments

`TEACHER`, `DEPUTY_PRINCIPAL`, `PARENT`, `CASHIER`, and `ACCOUNTS_CLERK` are not active default roles and do not appear in the active role catalog. Existing role definitions and memberships are preserved as inactive historical records. An authorized administrator can explicitly reassign these memberships; no automatic privilege conversion occurs. Cashier/accounts-clerk work maps to the new `FINANCE_ASSISTANT` role.

Guardian contact records and student-to-guardian relationships are retained. The parent portal is not required for the initial finance-focused release and is excluded from core navigation and onboarding. Invoice PDFs/email, SMS reminders, payment confirmations, statements, and digital receipts remain financial communication requirements.

## Permission matrix

| Permission | Principal | Bursar | Accountant | Finance Assistant | School Admin | Auditor |
| --- | --- | --- | --- | --- | --- | --- |
| Student/fee-account lookup | View | View | — | View | — | — |
| Fee structure and invoice management | Read | Manage | — | Read | — | Read |
| Payment recording/allocation/receipts | Read | Manage | — | Record/receipt | — | Read |
| Expense creation/submission | Read | Create/submit | — | Not by default | — | Read |
| Expense approval | ApprovalRule-bound | — | — | — | — | — |
| Budget visibility/approval | View/approve | View | View | — | — | View |
| Accounting, journal preparation/posting | — | — | Maintain/post | — | — | Read |
| Period and bank reconciliation | — | — | Manage/reconcile | — | — | Read reports |
| Financial reports/audit trails | Oversight | Finance | Accounting | — | — | Read |
| Users, roles, school settings | — | — | — | — | Manage | — |

This table summarizes default system grants. Fine-grained custom roles may vary, but role assignment cannot grant a manager permissions they do not hold for custom roles. Every mutation remains protected by its backend operation permission; approval rules and maker-checker checks apply independently.

## Dashboards

The server returns the membership's primary role name, `dashboard_key`, and effective permissions from `/api/v1/accounts/me/`. Core dashboards are Principal, Bursar, Accountant, Finance Assistant, School Administrator, and Auditor. Platform administration is independently guarded. Secondary responsibilities add operation permissions but do not change the primary dashboard.

## Assigning multiple responsibilities

An authorized school role manager can update another member through:

```http
PATCH /api/v1/schools/memberships/<membership-id>/
```

```json
{
  "role": "BURSAR",
  "additional_roles": ["ACCOUNTANT"]
}
```

The backend validates that all role definitions are active and belong to the active school, rejects self-assignment and duplicate roles, records the assigning user, and writes an audit event. Revoked assignments remain as history. Maker-checker compares the user identity—not the active role—so a user cannot approve their own transaction.

## Approval responsibilities

- Principal expense approvals require a matching `ApprovalRule` for school, resource type, amount, and an active assigned approval role.
- Bursars and Finance Assistants prepare/submit but do not receive default expense-approval grants.
- Budget approval uses the separate `budgets.approve` permission and maker-checker.
- Journal posting, journal reversal, payment reversal, and accounting-period closure are separately permissioned.
- Auditor default grants are read-only.

## Parent portal decision and compatibility

The portal is optional future functionality, not a core onboarding dependency. Existing guardian and student-guardian records are not deleted or converted to user memberships. The parent role and routes are retired from active default access while the legacy implementation can remain isolated until a separate product decision.

## Migration and historical data

Migrations deactivate legacy system role definitions and update core grants; they do not delete users, memberships, financial records, guardians, or guardian links. Legacy memberships remain visible to authorized school administrators and have no active RBAC grants until explicitly reassigned. Apply and verify migrations against PostgreSQL before production deployment.
