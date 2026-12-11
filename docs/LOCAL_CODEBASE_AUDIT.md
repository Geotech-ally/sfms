# SFMS Local Codebase Audit

**Audit date:** 2026-12-11
**Scope:** Existing repository under `Projects/sfms`
**Audit phase:** Phase One only - actual codebase inspection and verification baseline

## 1. Executive Summary

The repository contains a substantial Django REST and React implementation organized as a modular monolith. It includes tenant-aware models, JWT authentication, financial models and services, reporting endpoints, a Daraja client, frontend routes, Docker definitions, and a small test suite.

The application is **not yet runnable or verifiable from a clean environment**. The primary blocker is that the repository has no generated Django migration files: every app migration package contains only `__init__.py`. The backend dependencies and frontend `node_modules` are not installed in the current environment, Docker Compose is unavailable, and PostgreSQL/Redis have not been exercised. No test suite is currently being reported as passed.

The previous implementation report is broadly consistent with the source layout, but several of its statements remain unverified. In particular, RLS helpers exist, but no migration applies them. Celery tenant propagation exists, but worker and cross-task behavior has not been executed. M-Pesa callback handling exists, but live Daraja verification and callback integrity are not complete.

## 2. Repository and Architecture

### Implemented structure

- Django modular monolith under `backend/apps/`
- React 19/TypeScript/Vite frontend under `frontend/src/`
- PostgreSQL-oriented Django database configuration
- Redis/Celery configuration
- Docker Compose definitions for PostgreSQL, Redis, backend, worker, and beat
- API namespace under `/api/v1/`
- UUID primary keys for domain records
- Decimal fields for monetary values
- Existing test modules in tenants, accounting, and payments

### Django applications

The settings install tenants, accounts, schools, audit, academics, students, accounting, fees, payments, integrations, suppliers, approvals, expenses, budgets, reporting, notifications, and subscriptions.

### Intended vs actual

The modular-monolith boundaries are preserved; no evidence of microservices or a second backend framework was found. The frontend contains real API calls for the implemented routes rather than a completely static dashboard.

## 3. Database and Migration Status

### Implemented

- PostgreSQL as the configured Django database engine
- UUID, foreign-key, index, and uniqueness definitions on the models
- Positive-amount constraints and accounting date constraints
- Decimal financial fields using `DecimalField(max_digits=19, decimal_places=4)`
- Docker PostgreSQL volume and health check

### Missing or broken

- **Critical:** no numbered migration files exist under `backend/apps/*/migrations/`.
- Django migration commands cannot establish the database schema.
- Migration dependencies, initial migration order, and migration rollback cannot be verified.
- RLS SQL exists only as a Python helper in `apps.tenants.rls`; no `RunSQL` migration applies or removes policies.
- No evidence of a migration-time non-superuser RLS test role or policy verification.
- PostgreSQL 19 is referenced in the compose file and audit text, but the environment is not running the declared stack.

## 4. Multi-Tenancy and Isolation

### Implemented

- `X-School-ID` is not accepted as authorization in isolation: middleware looks up an active `SchoolMembership`.
- Suspended schools and inactive memberships are rejected.
- `TenantAwareManager` filters active school context and fails closed to `.none()` without context.
- `TenantAwareModel.save()` blocks cross-school writes when school context is active.
- The middleware clears context in `finally`.
- Middleware binds `SET LOCAL app.current_school_id` for PostgreSQL.
- Celery defines `TenantAwareTask` and injects/clears tenant context signals.
- Parent views filter linked students and guardians in several relevant endpoints.

### Missing or broken

- RLS is not installed through migrations and may not protect direct SQL or database users.
- `SchoolMembership` and `SchoolSubscription` are platform-wide rather than tenant-aware entities and need explicit platform access checks.
- Tenant context middleware only derives context when an `X-School-ID` header is present. Tenant endpoints correctly require active membership, but missing-header behavior is not fully exercised.
- `TenantAwareManager.unscoped()` remains available and must be reserved for explicit platform operations; platform endpoints and services need review for consistent use.
- Celery propagation has not been verified against Redis/PostgreSQL. Tasks that receive only a notification or record ID can lose tenant context if the caller omits `school_id` headers.
- Cross-school update, delete, export, and parent access tests are not complete.
- No live test has validated RLS under a non-superuser PostgreSQL role.

## 5. Authentication and Authorization

### Implemented

- Custom UUID Django user model
- JWT obtain/refresh endpoints
- Profile endpoint
- Active membership summary
- Platform-admin permission
- School-role permission factories
- Password validators with a 12-character minimum
- Role checks on school administration and privileged financial actions

### Missing or broken

- No registration endpoint or serializer was found.
- No password reset or password change endpoint was found.
- No logout/revoke endpoint is implemented; the frontend only removes local tokens.
- Simple JWT refresh-token rotation is enabled, but blacklist-after-rotation is false.
- Logout, refresh revocation, password reset, inactive users, and privileged endpoint tests are absent.
- Frontend route guards check only token presence and do not enforce role-specific navigation.
- The navigation shell exposes platform, parent, and school routes regardless of membership role.
- No live test of login, refresh, logout, or registration behavior exists.

## 6. Audit Logging

### Implemented

- Append-only `AuditLog` model
- Actor, action, resource type/id, timestamp, IP, user agent, and JSON metadata
- Model-level save/delete immutability guards
- Audit helpers used for school, student, payment, journal, reversal, and approval operations

### Missing or broken

- Database-level immutability is not enforced; Python model guards do not prevent SQL or direct ORM raw writes.
- Audit coverage is incomplete across login/logout, school suspension, fee adjustments, invoice voiding, bank reconciliation, and all administrative deletes.
- Audit metadata may contain comments and identifiers but no password/token logging was found.
- Audit views and audit protection depend on tenant/RBAC runtime tests.

## 7. Financial Integrity

### Fees and invoices

Implemented:
- Fee categories, structures, structure lines, invoice snapshot lines, adjustments, and student balance calculation
- Decimal arithmetic
- School/number and structure uniqueness constraints
- Historical invoice records

Missing or broken:
- No tests or migrations exercised invoice generation.
- No credit-note workflow or partial invoice adjustment workflow is complete.
- Invoice status is updated by payment allocation code, but reversal currently changes only payment status and does not reverse allocations or restore invoice status.
- Student balance calculation uses gross `total_paid` minus allocated payments, not a payment-to-allocation-only outstanding formula. This can mischaracterize unallocated payments and reversals.
- No opening-balance, invoice voiding, or historical fee migration workflow was verified.
- Fee generation does not verify that fee structure, student, and all line categories belong to the active school beyond ORM context constraints.

### Payments

Implemented:
- Decimal payment amounts
- External-reference uniqueness and idempotency-key uniqueness
- Atomic payment allocation and reversal functions
- `select_for_update()` for payment and invoice allocation
- Receipt creation
- Payment status and unallocated/allocated calculations

Missing or broken:
- Allocation has no idempotency key or allocation uniqueness constraint. Retried allocation requests may create duplicate rows.
- Reversal does not reverse allocation rows or reset invoice statuses.
- No receipt sequence or concurrency-safe sequence was found.
- PENDING/FAILED statuses exist but no complete verification workflow was found.
- Advance payment and unallocated payment behavior is modeled only in calculations, not a separate ledger/workflow.
- Cross-tenant allocation and concurrency tests are absent.
- Payment reversal has no accounting reversal integration.

### Accounting

Implemented:
- Chart of accounts, financial years, periods, journal entries/lines, bank accounts/transactions/reconciliation records
- Balanced journal validation
- Closed-period ordinary-posting rejection
- Idempotent journal posting
- Journal and line immutability guards
- Controlled reversal and trial balance
- Decimal-only service validation

Missing or broken:
- No migration has created constraints or tables.
- Journal line model permits total-zero or missing balance at model level; service validation is the main guard.
- Posted journal mutation can potentially bypass Python safeguards through direct bulk operations or raw SQL.
- Journal reversal permits a reversal into a closed period if its period is not marked closed, but this does not enforce the original financial-year/closed-period policy fully.
- Reversed entries are included in trial balance as posted line states, and implementation can cancel them with mirror entries. This needs period/report reconciliation tests.
- No complete general-ledger posting integration for invoices and payments was found.
- Accounting policy for immediate versus deferred revenue recognition is not represented.
- Bank reconciliation has a model but no executed matching, difference, or completion workflow was verified.
- Period closing, financial-year close, journal duplicate posting, and database-level immutability require tests.

### Expenses and budgets

Implemented:
- Supplier, expense category/request/payment, approval, budget, budget line, revision, and utilization models
- Maker-checker self-approval rejection
- Approver role checks

Missing or broken:
- Expense payment does not verify the amount against approved expense amount or remaining payable amount.
- Expense status can move directly to PAID by creating a payment; no separate accounting posting is evident.
- Budget revisions exist but no workflow/model view was found to create revisions or prevent self-approval.
- Utilization excludes budgets by academic year/period and may include actual expenses outside the budget term.
- Maker-checker test exists but no database transaction or concurrency test is complete.

## 8. M-Pesa and Daraja

### Implemented

- Environment-configured Daraja client
- STK Push initiation
- Callback endpoint
- Callback transaction state
- Duplicate callback short-circuit
- Idempotency key for recorded payments

### Missing or broken

- Callback secret is optional. If `DARAJA_CALLBACK_SECRET` is empty, any caller can reach the success/failure callback parsing path.
- Callback amount is not enforced against `MpesaSTKTransaction.amount`; metadata amount is accepted with a fallback to the requested amount.
- Callback AccountReference is not matched against the stored student/admission reference.
- Merchant/checkout identifiers are stored, but callback matching does not independently verify origin or Daraja signature.
- Daraja success callback alone plus a shared secret is not a sufficient substitute for full verification; a complete reconciliation query/process is absent.
- STK initiation creates the student transaction after initiating Daraja, but no amount range or phone format validation was found.
- No live sandbox or production environment test has been executed.
- Sandbox/production credentials, callback URL, public callback reachability, and result have not been independently verified.

## 9. Frontend

### Implemented

- Authentication provider and JWT storage
- Active-school selection
- Protected routes
- Responsive application shell and sidebar
- API fetch helper with bearer and school headers
- Dashboard, fees, payments, accounting, expenses, budgets, reports, students, parent, and platform routes
- Loading and empty states on selected pages
- Dashboard and some pages consume real `/api/v1/` endpoints

### Missing or broken

- Frontend dependencies are not installed, so no build or test has run.
- Navigation does not filter by role or platform-admin status.
- Fees page is read-only and does not expose invoice generation or fee structure management.
- Payments page is read-only and does not expose recording, allocation, reversal, or STK initiation.
- Accounting, expenses, budgets, and reports pages need to be compared against and exercised against every backend workflow.
- No global 401/403 handling or token refresh behavior was found.
- Search, pagination controls, detailed form validation, and mutation error handling are incomplete across workflow pages.
- LocalStorage stores the active school ID but does not prevent a stale unauthorized school ID; middleware rejects it server-side.
- Vitest configuration or tests exist only via package script; no test files were found.

## 10. API, Security and Infrastructure

### Security findings

1. **Critical / M-Pesa:** callback secret may be absent; callback amount and account reference are not verified.
2. **Critical:** RLS helper is not installed in migrations.
3. **Critical:** initial database schema cannot be created until migrations are generated and applied.
4. **High:** health endpoint returns raw database exception text, potentially exposing infrastructure details.
5. **High:** no registration/password reset/logout workflow.
6. **High:** payment reversal does not reverse allocations or invoice status.
7. **High:** allocation lacks idempotency and can be duplicated by retry.
8. **High:** audit log can be bypassed through raw SQL/direct database writes.
9. **Medium:** frontend exposes all route navigation regardless of role.
10. **Medium:** no live CSRF protection is relevant to JWT-only endpoints, but CORS and allowed origins must be verified in production.

### Infrastructure findings

- Docker and Docker Engine are available in the environment, but `docker compose` and `docker-compose` are unavailable.
- Docker Compose specifies PostgreSQL 19 and Redis 7.
- Backend Dockerfile should be verified for dependency, user, migration, and static-file behavior.
- No actual container build or service health run was completed.
- `CELERY_BROKER_URL` and Redis settings exist, but broker and worker behavior were not executed.

## 11. Existing Automated Tests

The repository contains:

- `backend/apps/tenants/tests/test_tenant_isolation.py`
- `backend/apps/accounting/tests/test_accounting_rules.py`
- `backend/apps/payments/tests/test_payments_and_approvals.py`

Coverage includes partial tenant-context assertions, audit immutability, balanced journal and reversal rules, closed periods, duplicate payments, and maker-checker self-approval. Negative coverage is limited.

## 12. Executed Verification Results

| Check | Result |
| --- | --- |
| Python source compilation | **Passed** - `python -m compileall -q .` completed successfully |
| Django migration dry run/check | **Not executed successfully** - Django is not installed in the current environment |
| Django system check | **Not executed successfully** - Django is not installed in the current environment |
| Django pytest suite | **Not executed** - Django and pytest dependencies/PostgreSQL are unavailable |
| Frontend production build | **Not executed successfully** - `node_modules` and `tsc` are absent |
| Frontend tests | **Not executed** - no dependencies and no test files found |
| Docker build/Compose stack | **Not executed** - Compose plugin/standalone command unavailable |
| PostgreSQL migration test | **Not executed** - no migrations and no running database |
| Redis/Celery integration | **Not executed** |
| Live M-Pesa/Daraja | **Not executed** - credentials and public callback not independently verified |

## 13. Repair Order

1. Generate and inspect initial Django migrations.
2. Add migration-based PostgreSQL RLS installation and verification.
3. Repair tenant context, school membership, and Celery propagation tests.
4. Implement/verify authentication, password reset, logout/revoke, and role navigation.
5. Add database constraints and tests for financial allocation/reversal atomicity.
6. Complete accounting posting/immutability and closed-period enforcement.
7. Harden and reconcile the Daraja callback.
8. Complete frontend mutation workflows and role-specific navigation.
9. Run backend, frontend, Docker, migration, and integration verification.
10. Update setup, architecture, security, database, testing, and README documentation.

## 14. Production Readiness

**Verdict: NOT READY FOR PRODUCTION or pilot processing of real financial transactions.**

The repository has the architecture and a strong amount of domain code, but it lacks a complete migration schema, live database verification, hardened M-Pesa callback handling, allocation/reversal integrity tests, and end-to-end frontend verification. No production readiness claim should be made until the repair phases below are executed and independently verified.
