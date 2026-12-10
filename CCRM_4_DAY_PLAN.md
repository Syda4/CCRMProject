# CCRM — 4-Day Delivery Plan (Dec 10 – Dec 13, 2026)

**Project:** Centralized College Corporate Relationship Management System (CCRM)  
**Start Date:** December 10, 2026  
**Final Deadline:** December 13, 2026  
**Architecture Reference:** [CCRM_ARCHITECTURE_AND_SCHEMA.md](./CCRM_ARCHITECTURE_AND_SCHEMA.md)

---

## Branching & Git Strategy

Each day has a dedicated feature branch stacked cleanly from the previous day's milestone so progress is auditable day by day and merged into `main` on December 13:

| Day | Date | Branch Name | Primary Focus |
| :--- | :--- | :--- | :--- |
| **Day 1** | Dec 10, 2026 | `day-1/architecture-db-foundation` | Architecture docs, Docker stack, PostgreSQL 16 schema & migrations, Auth/RBAC skeleton |
| **Day 2** | Dec 11, 2026 | `day-2/core-crm-mou-enquiry-api` | FastAPI CRUD & domain logic for Colleges, Contacts, MoUs, Deliverables, Enquiries & Follow-ups |
| **Day 3** | Dec 12, 2026 | `day-3/events-roster-celery-workers` | Events & Sessions, Student Engagements, Celery + Redis 7 batch roster ingestion & alert workers |
| **Day 4** | Dec 13, 2026 | `day-4/react-ui-integration-release` | React 19 + TypeScript + Tailwind UI, API integration, caching, E2E QA & `v1.0.0` release to `main` |

---

## Day-by-Day Execution Plan

### Day 1 — Dec 10, 2026: Architecture, DB Schema & Infrastructure Foundation
**Branch:** `day-1/architecture-db-foundation`

- **Deliverables:**
  1. Finalized design specification (`CCRM_ARCHITECTURE_AND_SCHEMA.md`) with ER & Class diagrams.
  2. Monorepo structure (`backend/`, `frontend/`, `docker-compose.yml` for PostgreSQL 16 + Redis 7).
  3. FastAPI async application bootstrap with OpenAPI metadata, structured logging, and `/health` check (DB + Redis).
  4. SQLAlchemy 2.0 async models & Alembic initial migration covering all 15 tables, monthly partitioned `audit_logs`, `GIN` indexes (`accreditation_meta`, `skills`, `diff_payload`), and partial unique indexes.
  5. JWT authentication + RBAC dependencies (`admin`, `partnership_manager`, `coordinator`, `viewer`) and seed data script.
- **Definition of Done:**
  - `alembic upgrade head` runs cleanly against PostgreSQL 16.
  - Swagger `/docs` renders with auth and health endpoints working.

---

### Day 2 — Dec 11, 2026: Core CRM APIs (Colleges, Contacts, MoUs & Enquiries)
**Branch:** `day-2/core-crm-mou-enquiry-api`

- **Deliverables:**
  1. **Colleges & Contacts API:** CRUD, department management, accreditation filtering via `JSONB`, and single-primary-contact enforcement per college.
  2. **MoU & Deliverables API:** MoU creation, renewal linkage (`parent_mou_id`), lifecycle state transitions (`draft` → `under_review` → `active` → `expiring_soon` → `expired`/`renewed`/`terminated`), optimistic locking (`version`), and deliverable progress tracking.
  3. **Enquiries & Follow-Ups API:** Enquiry intake, SLA deadline assignment (`sla_due_at`), one-click `convert_to_mou` and `convert_to_event`, and chronological `follow_up_activities` timeline.
  4. **Audit Middleware:** Automatic diff capture into `audit_logs` for create/update/status-change/soft-delete operations.
- **Definition of Done:**
  - Pytest integration suite passes for all core endpoints, including `409 Conflict` tests for optimistic locking and invalid MoU state transitions.

---

### Day 3 — Dec 12, 2026: Events, Student Engagements & Celery Automation
**Branch:** `day-3/events-roster-celery-workers`

- **Deliverables:**
  1. **Events & Sessions API:** Event lifecycle (`planned` → `registration_open` → `ongoing` → `completed`), multi-track `event_sessions`, dynamic `form_schema` validation, and automatic `mou_deliverables.completed_count` increment on completion.
  2. **Student Engagements API:** Student profiles, event registration (`registered`/`waitlisted`), attendance marking, assessment scores, feedback aggregation (`feedback_summary`), and unique `certificate_code` issuance + verification endpoint.
  3. **Celery + Redis 7 Background Tasks:**
     - `task_process_roster_import`: Chunked CSV/XLSX parsing, deduplication on `(college_id, email)` & `(college_id, roll_number)`, `roster_import_jobs` progress counters, and row-level `error_report`.
     - `task_check_mou_expiries`: Idempotent `90/60/30/7/0`-day expiry alerts guarded by `mou_alert_logs`.
     - `task_check_enquiry_slas` & `task_send_follow_up_reminders`: Automated in-app `notifications`.
     - `task_refresh_health_scores`: Nightly recalculation of `colleges.relationship_score` (0–100).
- **Definition of Done:**
  - Bulk roster upload processes 1,000+ student rows asynchronously with accurate `success_rows`/`failed_rows` and error report JSON.
  - Celery Beat tasks run idempotently without duplicate alert rows.

---

### Day 4 — Dec 13, 2026 (Deadline): React 19 UI, Integration, QA & Release
**Branch:** `day-4/react-ui-integration-release` → merged to `main` (`v1.0.0`)

- **Deliverables:**
  1. **React 19 + TypeScript + Tailwind CSS Workspace:**
     - **Executive Dashboard:** Relationship Health Score leaderboard, MoU Renewal Radar (90/60/30/7-day buckets), overdue follow-ups & SLA widgets, Redis-cached KPIs.
     - **College 360° View:** Departments, Institutional Contacts directory, MoU Deliverable Burn-rate progress bars, and unified Activity Timeline.
     - **Enquiry Kanban & Follow-up Drawer:** Drag/status pipeline, SLA countdown badges, and Convert-to-MoU / Convert-to-Event modals.
     - **Events & Student Roster Console:** Dynamic registration form builder, multi-session schedule view, CSV/XLSX bulk roster uploader with live polling/SSE job progress and downloadable error report.
  2. **Strict API Contracts & Performance:** TypeScript types generated from FastAPI OpenAPI schema, Redis caching + rate limiting, optimistic UI updates for follow-ups.
  3. **Final Verification & Release:** End-to-end smoke test across all workflows, documentation/README update, and merge of all milestones into `main` tagged `v1.0.0`.
- **Definition of Done:**
  - Full Docker Compose stack (`frontend`, `api`, `worker`, `beat`, `postgres`, `redis`) boots cleanly.
  - End-to-end demo flow passes before EOD December 13, 2026.
