# CCRM — Centralized College Corporate Relationship Management System

A scalable, Python full-stack **College Corporate Relationship Management System (CCRM)** designed for the **Object Automation Open Challenge** to centralize college partnerships, institutional contacts, MoUs & deliverables, events/workshops, student engagements, enquiries, and follow-up activities.

## Tech Stack
- **Frontend:** React 19 + TypeScript + Tailwind CSS (Vite)
- **Backend:** FastAPI (Async Python REST API + OpenAPI docs)
- **Database:** PostgreSQL 16 (Relational integrity + `JSONB` metadata + `GIN` & partial indexes + monthly partitioned `audit_logs`)
- **Background Workers:** Celery + Redis 7 (Automated MoU/SLA alerts, follow-up reminders, chunked batch student roster ingestion, nightly relationship health scoring)

## Planning & Architecture Documents
- [Architecture, PostgreSQL 16 Schema, ER & Class Diagrams](./CCRM_ARCHITECTURE_AND_SCHEMA.md)
- [4-Day Delivery Plan (Dec 10 – Dec 13, 2026)](./CCRM_4_DAY_PLAN.md)

## 4-Day Branch Roadmap (Deadline: Dec 13, 2026)

| Day | Date | Branch | Milestone |
| :--- | :--- | :--- | :--- |
| **Day 1** | Dec 10, 2026 | `day-1/architecture-db-foundation` | Architecture & schema design, Docker/env setup, dependencies (`backend/`, `frontend/`), DB migrations & Auth/RBAC foundation |
| **Day 2** | Dec 11, 2026 | `day-2/core-crm-mou-enquiry-api` | Colleges, Departments, Contacts, MoUs & Deliverables lifecycle, Enquiries & Follow-Up Activities APIs |
| **Day 3** | Dec 12, 2026 | `day-3/events-roster-celery-workers` | Events, Sessions, Student Engagements, Certificates & Celery + Redis 7 workers |
| **Day 4** | Dec 13, 2026 | `day-4/react-ui-integration-release` | React 19 + TypeScript UI, OpenAPI integration, caching, E2E QA & `v1.0.0` release to `main` |

## Local Environment Status
- **Backend dependencies:** `backend/requirements.txt` (installed in `backend/.venv`)
- **Frontend dependencies:** `frontend/package.json` (installed in `frontend/node_modules`)
- **Cache/Broker:** Redis (`redis-windows` 8.10.3)
- **Database:** PostgreSQL 16 (configured via local Admin install or Docker Compose)
