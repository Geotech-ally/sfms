# SFMS Role-Based Access Control

## Architecture

SFMS retains the database-backed Django RBAC architecture:

- `RoleDefinition` stores school-scoped or platform-scoped roles.
- `PermissionDefinition` stores granular operation permissions.
- `SchoolMembership` keeps its existing primary role and school relationship.
- `SchoolMembershipRoleAssignment` adds audited secondary responsibilities without changing membership identity or the primary dashboard.
- Platform roles and assignments remain separate from school permissions.

Backend DRF permission classes remain authoritative. The frontend consumes permissions and dashboard metadata from `/api/v1/accounts/me/`; it does not define authorization based on hardcoded role titles.

## Active Core Roles

| Role | Primary responsibilities and default grants |
| --- | --- |
| `PRINCIPAL` | Financial oversight, collection and budget monitoring, management/financial reports, audit review, and approvals allowed by `ApprovalRule`. No default journal posting or accounting period closure. |
| `BURSAR` | Fees and structures, invoices, payment recording/allocation, receipts, expense preparation/submission, suppliers, budget visibility, and finance reporting. No default expense approval or accounting posting. |
| `ACCOUNTANT` | Chart of accounts, journal preparation/posting, financial periods, bank reconciliation, and financial reports. Journal reversal is not granted by default. |
| `FINANCE_ASSISTANT` | Student and fee-account lookup, payment recording, receipts, and its own finance dashboard. Does not receive accounting, expense approval, or default expense creation permissions. Custom roles can add restricted preparation permissions when authorized. |
| `SCHOOL_ADMIN` | User/membership management, role assignment, and school settings. No default financial approval, payment, or unrestricted accounting access. |
| `AUDITOR` | Read-only financial, payment, expense, budget, report, and audit history. No create/update/post/reverse permissions. |
| `PLATFORM_ADMIN` | Platform-scoped school/subscription/configuration/usage/support permissions. Does not imply school financial access. |

`AUDITOR` is available for assignment but optional during school onboarding. School onboarding still requires an initial school administrator; it does not require an auditor.

## Deprecated Roles and Backward Compatibility

The following legacy system role definitions are deactivated, not deleted:

- `TEACHER`
- `DEPUTY_PRINCIPAL`
- `PARENT`
- `CASHIER`
- `ACCOUNTS_CLERK`

Existing membership rows, historical role codes, guardian profiles, and student-guardian links are preserved. Inactive role definitions contribute no permissions and are omitted from the active role catalog, preventing an old title from silently retaining access.

Authorized school administrators can view historical memberships at `/api/v1/schools/memberships/` and use the audited membership `PATCH` endpoint to select an active primary role and optional secondary roles. Until reassigned, a historical membership remains visible to administrators but has no RBAC grants. No automatic elevation or data rewrite is performed.

The `PARENT` portal implementation and guardian relationships remain in the repository as a possible future module, but no parent role is created in the active default catalog or exposed in core navigation/onboarding. Financial communications should use invoice PDFs/email, SMS reminders, payment confirmations, and digital receipts; delivery capabilities and providers are separate from RBAC.

## Permission Matrix

| Permission area | Principal | Bursar | Accountant | Finance Assistant | School Admin | Auditor |
| --- | --- | --- | --- | --- | --- | --- |
| Students / fee-account lookup | View | View | — | View | — | — |
| Fee setup / invoices | View | Manage / create | — | View | — | View |
| Payments / allocations / receipts | View | Record / allocate / issue | — | Record / issue | — | Read |
| Expense preparation | View | Create / submit | — | No default grant | — | Read |
| Expense approval | Rule-bound approval | — | — | — | — | — |
| Budgets | View / approve | View | View | — | — | View |
| Accounting / journals | — | — | Maintain / prepare / post | — | — | Read |
| Period management / reconciliation | — | — | Manage / reconcile | — | — | Read reports |
| Reports / audit | Management, financial, audit | Financial | Financial | — | — | Financial, audit |
| Users / roles / settings | — | — | — | — | Manage | — |

Permission grants can differ for authorized custom roles. Assignment requires `roles.assign`; custom grants are limited to permissions held by the assigning administrator. Backend permission checks remain required even where frontend navigation hides an operation.

## Multiple Responsibilities

Each school membership retains one primary role for compatibility, display, and dashboard routing. Authorized administrators may add multiple active secondary roles using `PATCH /api/v1/schools/memberships/<membership-id>/`:

```json
{
  "role": "BURSAR",
  "additional_roles": ["ACCOUNTANT"]
}
```

School permissions are the union of the active primary and secondary role definitions, constrained to that same school. Secondary assignments are school-scoped, recorded with the assigning user and timestamp, revocable, and separately audited. They cannot be applied across schools or to the administrator's own membership.

The union model enables small schools to delegate multiple responsibilities without weakening maker-checker: approval records compare the initiating and approving user identities, so a user cannot approve their own expense even when they hold an approval role in addition to the initiating role. Role union does not create an override of school scope, platform scope, approval rules, or per-operation permissions.

## Approval and Financial Separation

- Expense approval requires `expenses.approve`, an amount/resource/role-matching `ApprovalRule`, and maker-checker separation.
- Principal is the only default expense-approving school role. Approval rules determine which amounts are within that role's authority.
- Budget approvals use the separate `budgets.approve` permission and retain maker-checker checks.
- Journal posting, reversals, payment reversals, and period closure remain separate granular permissions; no role title alone bypasses their DRF checks.
- The default Accountant may post journals and manage periods, but does not automatically receive journal reversal permission.
- Auditors have read-only role grants; write actions require distinct operation permissions not held by the default Auditor.

## Dashboards and APIs

The active membership's primary role definition supplies its `dashboard_key`; the backend checks the matching `dashboard.<key>.view` grant. The frontend uses the server-provided dashboard key and permission list.

Active school roles are served by `GET /api/v1/schools/roles/`. Memberships and their secondary role summaries are returned by `GET /api/v1/schools/memberships/`. Membership assignment changes are audited; self-assignment, inactive roles, cross-school roles, and unauthorized membership access are rejected.

Core dashboards: Principal, Bursar, Accountant, Finance Assistant, School Administrator, and Auditor. Platform dashboard access is independently guarded by platform permissions. Parent/teacher/deputy/cashier dashboard links are removed from core routes; stale dashboard keys cannot access a dashboard because the backend requires an active primary role definition and matching permission.

## Migration and Verification

The additive migrations:

- Add secondary-role assignment storage without altering financial data or deleting memberships.
- Add the `FINANCE_ASSISTANT` school role and its scoped permissions.
- Deactivate existing legacy system-role definitions.
- Update active core system roles' permission grants to the current least-privilege defaults.
- Preserve historical legacy role codes in membership/approval records.

Verification commands:

```bash
cd backend
pytest --ds=config.settings.sqlite_test apps/rbac/tests/test_rbac_permissions.py
pytest --ds=config.settings.sqlite_test apps/tenants/tests/test_seed_demo_data.py
python manage.py check --settings=config.settings.sqlite_test
python manage.py makemigrations --check --dry-run --settings=config.settings.sqlite_test

cd ../frontend
npm test
npm run build
```

SQLite tests verify application-level authorization only and are not PostgreSQL/RLS evidence. Production deployment must apply migrations against PostgreSQL and independently verify database-level tenant isolation.
