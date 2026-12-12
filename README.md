# CCRM — Centralized College Corporate Relationship Management System

A scalable, Python full-stack **College Corporate Relationship Management System (CCRM)** built for the **Object Automation Open Challenge** to centralize college partnerships, institutional contacts, MoUs & deliverables, events/workshops, student engagements, enquiries, and follow-up activities.

## Tech Stack
- **Frontend:** React 19 + TypeScript + Tailwind CSS v4 + TanStack Query (Vite)
- **Backend:** FastAPI (Async Python REST API + OpenAPI docs)
- **Database:** PostgreSQL 16 (Relational integrity + `JSONB` metadata + `GIN` & partial indexes + monthly partitioned `audit_logs`)
- **Background Workers:** Celery + Redis 7 (Automated MoU/SLA alerts, follow-up reminders, chunked batch student roster ingestion, nightly relationship health scoring, dashboard caching & rate limiting)

## Planning & Documentation
- [Architecture, PostgreSQL 16 Schema, ER & Class Diagrams](./CCRM_ARCHITECTURE_AND_SCHEMA.md)
- [4-Day Delivery Plan (Dec 10 – Dec 13, 2026)](./CCRM_4_DAY_PLAN.md)
- [Day 1 Overview](./docs/DAY_1_FUNCTIONALITIES_OVERVIEW.md) | [Day 2 Overview](./docs/DAY_2_FUNCTIONALITIES_OVERVIEW.md) | [Day 3 Overview](./docs/DAY_3_FUNCTIONALITIES_OVERVIEW.md)

## Quick Start (Local Development)

### 1. Backend API & Workers
```powershell
cd backend
copy .env.example .env   # set your PostgreSQL 16 password in DATABASE_URL
.\.venv\Scripts\python.exe -m alembic stamp 0001_initial_ccrm_schema
.\.venv\Scripts\python.exe -m app.scripts.seed
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```
Start Celery Worker & Beat (with Redis running):
```powershell
.\.venv\Scripts\python.exe -m celery -A app.workers.celery_app:celery_app worker --loglevel=info --pool=solo
.\.venv\Scripts\python.exe -m celery -A app.workers.celery_app:celery_app beat --loglevel=info
```

### 2. Frontend UI (React 19 + Vite)
```powershell
cd frontend
npm run dev   # http://localhost:5173 (proxies /api -> http://localhost:8000)
```

### 3. Run Automated Tests & Build
```powershell
# Backend (15 tests)
cd backend
.\.venv\Scripts\python.exe -m pytest -v

# Frontend Type-check & Production Build
cd frontend
npm run build
```
