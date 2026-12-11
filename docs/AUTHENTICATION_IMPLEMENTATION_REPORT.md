# Authentication and Authorization Implementation Report

## Stage 1 — Existing Architecture Audit

### Backend identity and authentication

- `accounts.User` is the existing custom Django identity (`AUTH_USER_MODEL = "accounts.User"`), keyed by email. Passwords are handled by Django's password hashing and the project's configured validators require at least 12 characters.
- DRF uses `JWTAuthentication` and defaults to `IsAuthenticated`.
- Simple JWT is already installed. Access tokens last 15 minutes; refresh tokens last one day and rotate, but the blacklist app is not installed and rotation blacklisting is disabled.
- `POST /api/v1/auth/token/` and `POST /api/v1/auth/token/refresh/` are the only authentication endpoints. Login uses Simple JWT's default credential view; logout, account activation, registration/invitations, password reset/change, and school-selection endpoints do not exist.
- DRF has default anonymous/user throttling, but no dedicated login/reset throttle scopes. Existing immutable `AuditLog` supports platform events, but login attempts are not recorded.
- No email backend or email-verification settings are configured.

### Membership, tenant, and authorization

- `SchoolMembership` links the global user to one role in a school. The RBAC implementation adds database role definitions and permission grants; `/accounts/me/` reports active membership role/dashboard/permission data.
- The tenant middleware validates `X-School-ID` when Django's middleware user is authenticated. DRF permissions also resolve JWT-authenticated membership and revalidate school ownership; API access must continue to rely on that backend check, never the browser's selected ID.
- The frontend stores the selected school ID in local storage. This value is an untrusted request selector and is not sufficient authorization on its own.

### Frontend session and tests

- `AuthProvider` fetches `/accounts/me/`; route guards and the permission-aware navigation are already present.
- `LoginPage` calls the token endpoint and stores the access JWT in local storage. The refresh token is returned by the backend but is not stored or used by the frontend.
- There are no registration, forgot/reset-password, change-password, or school-selection pages. Logout clears local state only.
- No accounts-specific auth tests or frontend test files existed at audit time. Vitest is configured but has no test suite.

## Stages 2–8 — Architecture and Implementation

The existing custom Django user, DRF, Simple JWT, school memberships, database RBAC, tenant middleware, and role-aware frontend were reused. No parallel identity model or public user self-registration endpoint was added.

### Authentication endpoints

All endpoints are under `/api/v1/`:

| Method and path | Purpose |
| --- | --- |
| `GET /auth/csrf/` | Set/read the CSRF token used for browser-auth operations. |
| `POST /auth/login/` | Email/password authentication; returns a short-lived access token and sets the refresh cookie. |
| `POST /auth/token/` | Backward-compatible login alias. |
| `POST /auth/token/refresh/` | Read refresh token from HttpOnly cookie, rotate and blacklist the old token; return a new access token. |
| `POST /auth/logout/` | Blacklist refresh cookie and clear it. |
| `POST /auth/password-reset/` | Request reset email; response does not reveal whether the account exists. |
| `POST /auth/password-reset/confirm/` | Verify reset token, validate/set new password and revoke sessions. |
| `POST /auth/activate/` | Same signed, single-use password-setting flow for invited/onboarded accounts. |
| `POST /auth/password-change/` | Authenticated current-password check, password validation, and session revocation. |
| `POST /accounts/select-school/` | Verify active membership and record the selected-school event. |
| `POST /schools/invitations/` | School role manager creates/adds a member and sends activation when needed. |
| `POST /schools/onboard/` | Platform permission creates a school and initial school-administrator membership/invitation. |

### Session and token flow

- Login authenticates through Django's existing authentication backend and generic invalid-credential response. Disabled accounts are reported separately only when the submitted password is correct.
- Access JWT lifetime remains 15 minutes. It is held in JavaScript memory only, never localStorage.
- A one-day rotating refresh token is stored in a host-only HttpOnly cookie scoped to `/api/v1/auth/`. The `Secure` attribute is enabled by default outside DEBUG; SameSite defaults to `Lax`.
- Simple JWT's blacklist app is installed, rotation blacklists the previous token, and `CHECK_REVOKE_TOKEN` invalidates access/refresh tokens after password changes. Logout works with the cookie even when the access token has expired.
- Cookie-mutating browser authentication endpoints are CSRF-protected. The API client initializes the Django CSRF cookie/token and sends `X-CSRFToken`.
- The React API client attempts one cookie refresh after a protected API request receives 401. Concurrent refresh requests share one promise. A revoked/expired refresh clears the in-memory access token; network/service failures show an authentication error rather than silently pretending to log in.
- Logout clears token memory, school selection, and React Query data. Identity token-state changes clear stale cached user/data on login or expiry.

### Registration, reset, and account status

- Public self-registration is intentionally disabled. School users are created through permission-checked invitations; new users start inactive and receive an activation link.
- Platform school onboarding creates the initial School Administrator membership and activation email. Existing registered users can be assigned a membership by the authorized platform onboarding flow.
- Reset email responses are the same for known and unknown addresses. Django's password reset token generator provides expiry and single-use semantics; links put credentials in the URL fragment, not query strings, and the frontend removes the fragment from browser history after reading it.
- Django's configured validators apply to reset, activation, and password change. Reset/change blacklists outstanding refresh tokens and changes the password hash used for access-token revocation.
- Invitation/reset email delivery uses the configured Django email backend and raises on delivery failure; set SMTP/provider environment values before deployment.

### School selection, onboarding, and RBAC

- School selection validates an active membership, active role definition, and eligible school status. The browser's stored school ID remains only a selector; the tenant middleware and permission classes continue to validate every API request.
- Multiple active school memberships are returned by `/accounts/me/`. The user may switch through the school selector; the frontend changes the active ID only after backend selection succeeds.
- Role grants remain the RBAC database definitions and permission catalog documented in [RBAC_IMPLEMENTATION_REPORT.md](./RBAC_IMPLEMENTATION_REPORT.md). Login/profile responses do not include student, guardian, or financial data.
- School invitations require `roles.assign`; role codes are validated against the active school, self-invitation is rejected, and custom-role grants cannot exceed the manager's permissions. Built-in role assignment follows the existing authorized role-manager policy.
- Platform onboarding requires `platform.schools.manage`; platform permissions do not authorize school-finance operations.
- Authentication login successes/failures, logout, reset/change/activation events, school selection, invitations, and school onboarding are written to the immutable audit log. Passwords and tokens are not recorded.

### Frontend pages and routing

- Login: `/login`
- Forgot password: `/forgot-password`
- Reset password: `/reset-password`
- Account activation: `/activate`
- Authenticated password change: `/settings/password`
- School invitation form: `/school/users/invite` (requires `roles.assign`)
- Protected routes wait for session bootstrap and retrieve role/permissions from `/accounts/me/`. Login redirects to the default active membership's dashboard, or platform administration when the user has platform access but no school membership.
- A user with multiple school memberships starts at the default membership and can explicitly switch schools.

### Security configuration

- Default anonymous/user API throttles remain. Login uses `5/minute`, token refresh `30/minute`, and password reset/confirmation `3/hour`; the base/production cache is shared Redis. Local and test settings intentionally use process-local caches.
- CORS credentials are enabled only for explicitly configured `CORS_ALLOWED_ORIGINS`; configure matching `CSRF_TRUSTED_ORIGINS`. Never use wildcard origins with credentials.
- Refresh-cookie settings, front-end link base URL, Redis cache, and email delivery are configured through environment variables. Production cookie `Secure` defaults on; production also uses HTTPS redirect, secure session/CSRF cookies, HSTS, and no-referrer policy.
- The only platform-wide selection state held in localStorage is the school ID, which is not an authorization credential. Access and refresh tokens are not stored there.

## Verification Results

Using the repository's isolated local SQLite test configuration:

- Backend auth + RBAC + tenant + demo-seed + payment tests: **39 passed** (including successful/failed/disabled login, CSRF, login throttle, refresh rotation/replay, expired refresh/access, logout revocation, generic reset, reset expiry/reuse, password change, invitations/activation, platform onboarding, multiple-school selection, inactive/cross-school denial, RBAC restrictions, parent links, and seed-account coverage).
- Django `manage.py check`: **passed**, no issues.
- Django `makemigrations --check --dry-run`: **passed**, no model changes detected.
- Frontend `npm test`: **3 passed** for memory-only access-token storage, refresh retry with CSRF/cookie credentials, and revoked-session clearing.
- Frontend `npm run build`: **passed**.
- Ruff check on changed authentication/onboarding source and tests: **passed**.
- `git diff --check`: **passed**.

The tests do not constitute PostgreSQL/RLS verification. Existing full accounting suite has a pre-existing journal-reversal failure documented in the RBAC report.

## Stage 9 — Remaining Work and Deployment Notes

- Configure production Redis, SMTP/provider email, HTTPS, `CSRF_TRUSTED_ORIGINS`, `CORS_ALLOWED_ORIGINS`, `AUTH_FRONTEND_BASE_URL`, and appropriate cookie policy before enabling user onboarding.
- If frontend/API are cross-site rather than same-site, set `AUTH_REFRESH_COOKIE_SAMESITE=None` and keep Secure cookies enabled, then test CSRF/CORS behavior in the deployed browser topology.
- Run migrations against PostgreSQL and verify blacklist-table migrations and RLS policies before production rollout.
- Frontend tests currently focus on the API session client; component-level route and account-page tests are not yet present.
- There is intentionally no public self-registration. User creation is via a school invitation or privileged platform onboarding.
- The `/schools/register/` legacy platform endpoint can create a school without an initial administrator. Prefer `/schools/onboard/` for new tenants.
