# Multi-Tenant Isolation & Security

1. **Zero-Trust `X-School-ID`:** `TenantContextMiddleware` never accepts `X-School-ID` as authorization. It queries `SchoolMembership` for `(request.user, school_id, is_active=True)` and returns `403 Forbidden` if absent.
2. **Fail-Closed ORM:** `TenantAwareManager` filters all queries to `get_current_school_id()` and returns `.none()` when no context is active.
3. **Connection-Pool Safety:** `TenantContextMiddleware` resets `contextvars` in `finally` and binds `SET LOCAL app.current_school_id` inside PostgreSQL transactions.
4. **Celery Propagation:** `TenantAwareTask` injects `school_id` into task headers and clears `contextvars` on `task_postrun`.
5. **Parent Portal Isolation:** Users with `SchoolRole.PARENT` are filtered strictly to `Student` records linked via `StudentGuardian -> Guardian(user=request.user)`.

## Kenya Data Protection Act, 2019 Considerations
- Collect only necessary student/guardian PII, enforce RBAC & audit logging on access, and retain statutory financial ledgers even when a school subscription is suspended.
- **Legal Review Required:** Formal Data Protection Impact Assessment (DPIA), ODPC registration, and privacy notice wording must be reviewed by qualified Kenyan legal counsel prior to commercial launch.
