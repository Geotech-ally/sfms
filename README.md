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
`seed_demo_data` creates or refreshes these local test accounts:

| Role | Email |
| --- | --- |
| School administrator / bursar | `bursar@siayahigh.ac.ke` |
| Principal (useful for maker-checker testing) | `principal@siayahigh.ac.ke` |

Both use `DemoSchool!2026` by default. Set `SFMS_DEMO_PASSWORD` in `.env` to choose another password (minimum 12 characters). The seed command resets these demo users' passwords each time it runs and is disabled unless Django `DEBUG=True`. These credentials are for local testing only; never use them in production.

After starting the frontend, sign in at `http://localhost:5173/login`.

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
- [Accounting Rules](docs/ACCOUNTING_RULES.md)
- [Tenant Isolation & Kenya DPA 2019](docs/TENANT_ISOLATION.md)
- [Testing Guide](docs/TESTING.md)
- [Final Implementation Audit](docs/FINAL_IMPLEMENTATION_AUDIT.md)
