# RBAC Implementation Report

## Summary

The existing Django/DRF and React application now resolves school authorization from database-backed role definitions and permission grants. School permissions are bound to an active membership in the active school; platform permissions are held separately and do not grant school-finance access. The existing modular monolith, JWT authentication, tenant middleware, and PostgreSQL RLS configuration were retained.

The system keeps the existing one-role-per-school-membership model. Multiple simultaneous school roles were not added because the existing membership model supports one role per school.

## Authorization Audit

Before the implementation:

- `accounts.User` was the platform-wide identity and included an `is_platform_admin` flag.
- `schools.SchoolMembership` stored one hardcoded `SchoolRole` choice and an active flag. The role was not associated with database permission grants.
- `has_school_role()` and several DRF endpoints authorized using Python role lists. The platform-admin permission relied on the user boolean.
- Tenant middleware verified `X-School-ID` against an active school membership, established request-local tenant context, and bound PostgreSQL's `app.current_school_id` for RLS.
- `/accounts/me/` returned membership role names but not effective permission codes.
- The frontend fetched the current user but had no permission-aware route guards; the sidebar was shared and financial dashboards were not separated by role.
- Parent/student filtering existed in relevant endpoints, but authorization coverage was incomplete.

## Database Roles and Permissions

Database records are defined by `PermissionDefinition`, `RoleDefinition`, and `PlatformRoleAssignment` in the RBAC app. Built-in role templates and their permission grants are initialized for new and existing schools. School role assignments resolve only to role definitions owned by that same school. Permission resolution ignores inactive permissions, inactive roles, missing roles, and roles belonging to another school.

School role templates:

- **Principal / Headteacher** — management and financial summaries, authorized reports, audit activity, expense decisions (only with a matching approval rule), and budget visibility. No unrestricted accounting configuration or posted-entry editing grant.
- **Deputy Principal** — academic and assigned-class information, management reports, and explicitly delegated financial summary permission.
- **Bursar / Finance Officer** — fee structures, invoices, payments and allocations, receipts, expense preparation/submission, suppliers, and financial reports. No default expense approval grant.
- **Accountant** — accounting records, chart of accounts, journals, periods, reconciliations, and financial reports.
- **Cashier** — permitted student/fee lookup, payment recording, receipts, and own recorded-payment dashboard activity. No approval or accounting-configuration grant.
- **Teacher** — academic information and assigned classes/students; no financial-management permission.
- **Parent / Guardian** — linked-student information, statements, invoices, balances, payment history, receipts, and notifications, filtered through guardian links.
- **School Administrator** — school users, memberships, role assignment, school settings, and permitted operational information; no default financial permission.
- **Auditor** — authorized accounting, financial reports, and audit activity.
- Existing **Accounts Clerk** membership remains supported and receives a limited cashier-style dashboard.
- **Platform Administrator** is a separate platform-scoped role for school registration, subscriptions, usage, configuration, and support. It does not imply school financial permissions.

The permission catalog includes student create/view/update/delete; academic view; fee view/manage; invoice view/create; payment view/record/allocate/reverse; receipt issue; accounting view, account, journal, and period actions; bank reconciliation; expense view/create/submit/approve; supplier and budget actions; financial and management reports; audit view; user and role management; school settings; notifications; role-dashboard access; and platform school, subscription, usage, configuration, and support actions.

School role definitions can be listed and custom roles can be created through the school roles API. Authorized role managers can assign predefined school roles to other users; custom role assignments are constrained to the manager's own permissions. Users cannot assign or elevate their own membership, and school roles cannot grant platform permissions. The membership API validates role definitions against the active school. Memberships remain single-role.

## Backend Authorization Changes

- Added centralized school and platform permission checks and a database-backed compatibility implementation of `IsPlatformAdmin`.
- `/accounts/me/` now returns active membership role names, dashboard keys, effective school permission codes, and platform permission codes.
- Converted sensitive student, academic, fee, payment, accounting, expense, budget, supplier, audit, reporting, school-administration, and subscription endpoints to permission-based checks.
- Teacher and deputy class/student queries are limited to explicitly assigned classes. Parent queries are limited to linked students.
- Expense decisions require the `expenses.approve` permission, a school/amount/role-matching `ApprovalRule`, and maker-checker separation. An initiator cannot approve their own submission.
- Platform APIs use platform-scoped grants. A platform grant alone does not satisfy school permissions.
- Added school-scoped class/staff assignments for assigned-class dashboards and queries.
- Updated demo data so the bursar login receives the Bursar role rather than School Administrator.

## Dashboard Routes

School dashboard API: `GET /api/v1/reporting/dashboard/<dashboard_key>/`. The active role's dashboard key and permission must match the request. The legacy `GET /api/v1/reporting/dashboard/` remains available but is subject to the same active-role check.

Platform dashboard API: `GET /api/v1/reporting/platform-dashboard/`, guarded by `platform.usage.view`.

Frontend routes:

- `/dashboard/principal`
- `/dashboard/deputy`
- `/dashboard/bursar`
- `/dashboard/accountant`
- `/dashboard/cashier`
- `/dashboard/teacher`
- `/dashboard/parent`
- `/dashboard/school_admin`
- `/dashboard/auditor`
- `/platform`

Role dashboards use different real-data metrics, activity, and charts. Parent figures and charts use only linked students; teacher and deputy operational data use assigned classes; cashier activity is limited to their recorded payments. Platform metrics cover school/subscription/user totals and do not expose school-level financial records. The chart module is lazy-loaded.

Financial and operational navigation is filtered using `/accounts/me/` permissions. Frontend guards improve navigation and user feedback but are not relied upon for API security.

## Migrations

- `backend/apps/rbac/migrations/0001_initial.py`
- `backend/apps/schools/migrations/0002_schoolmembership_role_definition_and_more.py`
- `backend/apps/academics/migrations/0003_classstaffassignment.py`
- `backend/apps/approvals/migrations/0002_alter_approvalrule_required_role.py`

## Verification

Commands used in the local environment:

- Django `manage.py check` with temporary SQLite settings: **passed**, no issues.
- Django `makemigrations --check --dry-run` with temporary SQLite settings: **passed**, no model changes detected.
- Targeted pytest run for RBAC, tenant isolation, and payments: **19 passed** after adding role-assignment and expense maker-checker regression tests; one existing pagination ordering warning.
- Backend Ruff unused-import checks for the changed source modules and RBAC tests: **passed**.
- Frontend `npm run build`: **passed**. Output includes a separately loaded chart chunk (~397 KB) and main JS chunk (~342 KB).
- Frontend `npm test`: **not passed** because Vitest found no test files in the repository.
- Accounting tests: **2 passed, 1 failed**. Existing `test_balanced_journal_and_reversal_reconcile_to_zero` fails because the reversal service supplies no journal lines (`A journal entry must contain at least two lines`). This failure is outside the RBAC changes and remains unresolved.
- `git diff --check`: **passed**.

SQLite was used only as a local test workaround. PostgreSQL behavior and RLS enforcement were not exercised in this environment.

## Remaining Risks and Deployment Requirements

- Configure school-specific `ApprovalRule` rows before enabling expense decisions. Without a matching rule, approval is denied. No approval-rule administration UI/API was added.
- Run migrations and verify tenant RLS policies and all permission-sensitive flows against PostgreSQL before production.
- The existing accounting reversal test failure remains a blocker for claiming the accounting suite passes.
- No frontend test files currently exist; add targeted tests for route and navigation behavior as that test suite is established.
- Memberships support one school role at a time. Custom role creation is available, but role update/delete and multi-role assignments are not.
- The legacy `is_platform_admin` field remains for compatibility and is synchronized to a database platform assignment. Production role provisioning should be controlled and audited; do not expose this field for user self-service.
