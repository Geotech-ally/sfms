# SFMS Approved Technology Stack

Verified against official release documentation and package registries as of **December 2026**.

| Technology | Selected Version | Official Documentation | Reason for Selection | Compatibility Requirements | Upgrade Policy |
| --- | --- | --- | --- | --- | --- |
| Python | 3.12+ (Docker `python:3.12-slim`) | https://www.python.org/downloads/ | Active security support and required minimum for Django 6.0+ | Required by Django 6.1.x | Track minor security patches; evaluate 3.13/3.14 annually |
| Django | 6.1.4 (`>=6.1.4,<6.2`) | https://www.djangoproject.com/download/ | Latest stable release with modern ORM & security defaults | Python 3.12–3.14; PostgreSQL 14+ | Apply patch releases immediately; plan upgrade to 6.2 LTS |
| Django REST Framework | 3.18.3 (`>=3.18.3,<3.19`) | https://www.django-rest-framework.org/ | Mature REST API serialization, permissions, and throttling | Django 5.2, 6.0, 6.1 | Pin minor series; test serializer/permission changes |
| djangorestframework-simplejwt | 5.5.1 (`>=5.5.1,<5.6`) | https://pypi.org/project/djangorestframework-simplejwt/ | Stateless JWT access + refresh rotation for SPA clients | Django & DRF | Monitor security advisories; rotate signing keys on compromise |
| PostgreSQL | 19 (`postgres:19-alpine`) | https://www.postgresql.org/docs/release/ | Latest stable major release with Row-Level Security & `NUMERIC` precision | `psycopg` 3.3+ | Major upgrades via `pg_upgrade` after staging verification |
| psycopg | 3.3.10 (`>=3.3.10,<3.4`) | https://pypi.org/project/psycopg/ | Modern PostgreSQL 3 driver with native async & binary support | Python >=3.10 | Keep aligned with PostgreSQL client library |
| Celery | 5.7.0 (`>=5.7.0,<5.8`) | https://docs.celeryq.dev/en/stable/ | Reliable distributed background jobs & Beat scheduling | Redis 7+, Python 3.12 | Test task serialization & signal hooks on upgrades |
| Redis | 7 (`redis:7-alpine`) | https://redis.io/docs/ | Broker and result backend for Celery and throttling cache | Celery 5.7+ | Pin major tag in production |
| React | 19.3.1 (`^19.3.1`) | https://react.dev/ | Latest stable UI library with concurrent rendering | Node.js LTS, TypeScript 5.6+ | Lock via `package-lock.json` |
| Tailwind CSS | 4.3.5 (`^4.3.5`) | https://tailwindcss.com/ | Utility-first responsive design system | `@tailwindcss/vite` | Verify CSS utility output on minor bumps |
| Vite | 6.0.3 (`^6.0.3`) | https://vite.dev/ | Fast TypeScript bundling and dev proxy | Node.js 18+/20+ | Pin in `package-lock.json` |
| TanStack Query | 5.62.0 (`^5.62.0`) | https://tanstack.com/query/latest | Authoritative server-state caching and invalidation | React 19 | Keep cache keys tenant-scoped |

> **Verification Note:** Dependency manifests (`backend/requirements.txt`, `frontend/package.json`) are pinned to these verified versions. Full lockfile generation (`pip freeze` / `npm install`) must be executed in a networked build environment.
