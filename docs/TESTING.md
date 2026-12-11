# Testing & Verification Guide

## Backend Test Suite (`pytest`)
- `apps/tenants/tests/test_tenant_isolation.py` — Forged `X-School-ID` rejection, verified school access, context cleanup, `AuditLog` immutability.
- `apps/accounting/tests/test_accounting_rules.py` — Unbalanced journal rejection, idempotent posting, reversal reconciliation, closed-period enforcement.
- `apps/payments/tests/test_payments_and_approvals.py` — Duplicate payment reference blocking, maker-checker self-approval rejection.

Run inside Docker against PostgreSQL 19:
```bash
docker compose exec backend pytest
```

## Frontend Tests (`vitest`)
```bash
cd frontend && npm install && npm run build && npm test
```
