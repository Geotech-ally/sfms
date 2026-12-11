# School Financial Management System (SFMS)

Enterprise-grade, multi-tenant cloud SaaS for Kenyan secondary schools.

## 1. Prerequisites
- Docker & Docker Compose
- Node.js 20 LTS (or 18+) & npm (for running the React frontend locally)

## 2. Environment Configuration
```bash
cp .env.example .env
```
Edit `.env` and set strong local values for `DJANGO_SECRET_KEY` and `POSTGRES_PASSWORD`. Never commit `.env` to version control.

## 3. Start Backend, PostgreSQL 19, Redis 7 & Celery (Docker Compose)
```bash
docker compose up --build -d
```

## 4. Database Migrations & Demo Seed Data
```bash
docker compose exec backend python manage.py check
docker compose exec backend python manage.py makemigrations
docker compose exec backend python manage.py migrate
docker compose exec backend python manage.py seed_demo_data
```

If running Django directly from a virtual environment instead of Docker, run these from `backend/` against the same database used by `runserver`:
```bash
python manage.py migrate
python manage.py seed_demo_data
```

The seed command creates one login for every built-in school role and a separate platform administrator. All accounts use `DemoSchool!2026` by default; override it with `SFMS_DEMO_PASSWORD` in `.env`. Each run resets these demo accounts to the configured password. These development accounts are only created when `DEBUG=True`.
For a native virtual-environment run, `manage.py` does not load `.env` itself: either use the default password or export `SFMS_DEMO_PASSWORD` in that terminal before running the seed command. Docker Compose loads values from `.env` into the container.

| Role | Login |
| --- | --- |
| School Administrator | `schooladmin@siayahigh.ac.ke` |
| Principal / Headteacher | `principal@siayahigh.ac.ke` |
| Deputy Principal | `deputy@siayahigh.ac.ke` |
| Bursar / Finance Officer | `bursar@siayahigh.ac.ke` |
| Accountant | `accountant@siayahigh.ac.ke` |
| Cashier | `cashier@siayahigh.ac.ke` |
| Teacher | `teacher@siayahigh.ac.ke` |
| Accounts Clerk | `accounts.clerk@siayahigh.ac.ke` |
| Internal Auditor | `auditor@siayahigh.ac.ke` |
| Parent / Guardian | `parent@siayahigh.ac.ke` |
| Platform Administrator | `platformadmin@siayahigh.ac.ke` |

The demo parent is linked to the seeded student. The teacher and deputy are assigned to the demo class. The platform administrator is not a Django superuser. Do not use these credentials outside local development/testing.

## 5. Start Frontend (Vite + React 19 + Tailwind CSS 4)
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173` in your browser (Vite proxies `/api` requests to `http://localhost:8000`).

To create a production frontend bundle:
```bash
npm run build
```

## 6. Running Automated Tests
Backend (`pytest` against PostgreSQL):
```bash
docker compose exec backend pytest
```
Frontend (`vitest`):
```bash
cd frontend && npm test
```

## 7. Documentation
- [Technology Stack](docs/TECH_STACK.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Authentication and Authorization](docs/AUTHENTICATION_IMPLEMENTATION_REPORT.md)
- [RBAC Implementation](docs/RBAC_IMPLEMENTATION_REPORT.md)
- [Accounting Rules](docs/ACCOUNTING_RULES.md)
- [Tenant Isolation & Kenya DPA 2019](docs/TENANT_ISOLATION.md)
- [Testing Guide](docs/TESTING.md)
- [Final Implementation Audit](docs/FINAL_IMPLEMENTATION_AUDIT.md)
