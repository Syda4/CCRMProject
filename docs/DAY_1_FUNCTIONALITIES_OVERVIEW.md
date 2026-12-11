# CCRM Day 1 Branch — Detailed Functionalities Overview

**Repository:** `Syda4/CCRMProject`  
**Branch:** `day-1/architecture-db-foundation`  
**Latest Commit:** `a329f25`  
**Date:** December 11, 2026  

---

## 1. Executive Summary

The `day-1/architecture-db-foundation` branch establishes the complete backend foundation, relational + `JSONB` PostgreSQL 16 schema, containerized infrastructure, authentication/RBAC security layer, audit logging, database verification/seeding utilities, and automated unit tests for the **Centralized College Corporate Relationship Management System (CCRM)**.

### Commit History on `day-1/architecture-db-foundation`
| Commit | Summary |
| :--- | :--- |
| `63ae65c` | Initialized CCRM architecture docs, 4-day plan, `.gitignore`, and dependency manifests |
| `5ff1268` | Added Day 1 progress checklist (`docs/DAY_1_PROGRESS.md`) |
| `74612ad` | Built FastAPI core, 16 SQLAlchemy ORM models, Alembic initial migration, standalone SQL DDL, seed script, and schema tests |
| `9b3dff7` | Cleaned up stray temp file and added `~$*` ignore rule to `.gitignore` |
| `a329f25` | Completed RBAC dependencies, Auth & Users REST APIs, Audit service, Docker Compose/Dockerfile, DB verifier, and functional tests |

---

## 2. Architecture, Configuration & Container Infrastructure

### 2.1 Typed Application Configuration
- **`backend/app/core/config.py` (`Settings`, `get_settings`)**
  - Uses `pydantic-settings` (`BaseSettings`) with `.env` loading and `@lru_cache` singleton caching.
  - Configures `database_url`, `redis_url`, `celery_broker_url`, `celery_result_backend`, `jwt_secret_key`, `jwt_algorithm` (`HS256`), `access_token_expire_minutes` (`60`), and `cors_origins`.
- **`backend/.env.example`**: Provides the environment template for local PostgreSQL 16, Redis, and JWT secrets without committing real credentials.

### 2.2 Async Database & Redis Connectivity
- **`backend/app/core/database.py`**
  - Creates an async SQLAlchemy 2.0 engine (`asyncpg` driver) with `pool_pre_ping=True`, `pool_size=10`, and `max_overflow=20`.
  - Exposes `AsyncSessionLocal` (`expire_on_commit=False`, `autoflush=False`), declarative `Base`, and the request-scoped `get_db()` dependency.
- **`backend/app/core/redis.py`**
  - Provides `create_redis_client()` and `ping_redis()` for non-blocking Redis health verification.

### 2.3 Structured Logging & Containerization
- **`backend/app/core/logging.py` (`configure_logging`)**: Standardized timestamped console logging (`level | logger | message`).
- **`docker-compose.yml`**: Defines `postgres` (`postgres:16-alpine`), `redis` (`redis:7-alpine`), and `api` services with healthchecks and persistent volumes (`ccrm_pgdata`, `ccrm_redisdata`).
- **`backend/Dockerfile`**: Builds the FastAPI service on `python:3.12-slim` running `uvicorn app.main:app` on port `8000`.

---

## 3. Database Schema, ORM Models & Migrations (16 Tables)

### 3.1 Shared Mixins & Domain Enumerations
- **`backend/app/models/base.py`**:
  - `UUIDMixin`: UUIDv4 primary key with PostgreSQL `gen_random_uuid()` server default.
  - `TimestampMixin`: Timezone-aware UTC `created_at` and `updated_at` columns.
  - `SoftDeleteMixin`: Nullable `deleted_at` column and `soft_delete()` domain helper.
- **`backend/app/models/enums.py`**: Defines **24 `StrEnum` types** shared across ORM models and Pydantic schemas (`UserRole`, `AuditAction`, `CollegeType`, `CollegeTier`, `CollegeStatus`, `ContactRole`, `ContactStatus`, `MoUType`, `MoUStatus`, `DeliverableType`, `DeliverableStatus`, `EnquirySource`, `EnquiryType`, `Priority`, `EnquiryStatus`, `ActivityType`, `ActivityOutcome`, `ActivityStatus`, `EventType`, `EventMode`, `EventStatus`, `RegistrationStatus`, `JobStatus`, `NotificationCategory`).

### 3.2 Implemented PostgreSQL 16 Tables (`backend/app/models/`)
| Module | Table | Key Columns, Constraints & Indexes |
| :--- | :--- | :--- |
| `user.py` | `users` | `id`, unique `email`, `full_name`, `password_hash`, `role`, `region_scope`, `is_active`, `last_login_at` |
| `user.py` | `audit_logs` | Composite PK `(id, created_at)`, **monthly `RANGE (created_at)` partitioned**, `actor_id`, `entity_type`, `entity_id`, `action`, `diff_payload` (`GIN` index), `ip_address` (`INET`) |
| `college.py` | `colleges` | Unique `code`, `college_type`, `tier`, `status`, location index `(country, state, city)`, `accreditation_meta` (`JSONB` + `GIN`), `relationship_score` (`CHECK 0..100`), `account_owner_id`, soft delete |
| `college.py` | `departments` | Unique `(college_id, name)`, `student_strength` (`CHECK >= 0`), `metadata` (`JSONB`) |
| `college.py` | `institutional_contacts` | `role_category`, partial unique index `uq_contacts_primary_per_college` (`is_primary = true AND deleted_at IS NULL`), partial unique index `uq_contacts_active_email_per_college`, `communication_prefs` (`JSONB`) |
| `mou.py` | `mous` | Unique `mou_number`, self-referencing `parent_mou_id`, `CHECK (expiry_date >= effective_date)`, partial index `ix_mous_active_expiry`, `terms_metadata` (`JSONB`), optimistic lock `version`, soft delete |
| `mou.py` | `mou_deliverables` | `deliverable_type`, `target_count` (`CHECK > 0`), `completed_count` (`CHECK >= 0`), `due_date`, `status` |
| `mou.py` | `mou_alert_logs` | Unique `(mou_id, alert_threshold_days)` for idempotent Celery alert dispatches, `recipients` (`JSONB`), `celery_task_id` |
| `enquiry.py` | `enquiries` | `source`, `enquiry_type`, `priority`, `status`, `converted_mou_id`, `converted_event_id`, `sla_due_at`, composite index `ix_enquiries_pipeline_sla`, `custom_fields` (`JSONB`), optimistic lock `version`, soft delete |
| `enquiry.py` | `follow_up_activities` | Linked to college, optional contact/enquiry/MoU/event, `next_follow_up_at`, composite index `ix_follow_up_owner_schedule`, soft delete |
| `event.py` | `events` | `event_type`, `mode`, `CHECK (end_at > start_at)`, `CHECK (capacity IS NULL OR capacity > 0)`, `form_schema` (`JSONB`), `feedback_summary` (`JSONB`), soft delete |
| `event.py` | `event_sessions` | Child track/speaker sessions (`speaker_name`, `speaker_affiliation`, `track_name`, `CHECK (session_end > session_start)`, `metadata` `JSONB`) |
| `event.py` | `students` | Partial unique indexes `uq_students_active_roll` and `uq_students_active_email`, `cgpa` (`CHECK 0.00..10.00`), `skills` (`JSONB` + `GIN jsonb_path_ops`), `profile_meta` (`JSONB`), soft delete |
| `event.py` | `student_engagements` | Unique `(student_id, event_id)`, `registration_status`, `attendance_marked_at`, `assessment_score`, `feedback_rating` (`CHECK 1..5`), `submission_answers` (`JSONB`), unique `certificate_code` |
| `operations.py` | `roster_import_jobs` | Unique `celery_task_id`, `file_url`, `status`, non-negative row counters, `error_report` (`JSONB`) |
| `operations.py` | `notifications` | `category`, `title`, `message`, `entity_ref` (`JSONB`), partial index `ix_notifications_unread_user` (`WHERE is_read = false`) |

### 3.3 Migrations & Standalone SQL DDL
- **Alembic (`backend/alembic.ini`, `backend/alembic/env.py`, `backend/alembic/versions/0001_initial_ccrm_schema.py`)**:
  - Async Alembic runner reading `Settings.database_url`.
  - Revision `0001_initial_ccrm_schema` creates all 16 tables, indexes, constraints, `pgcrypto` extension, and `audit_logs` partitions (`2026_12` through `2027_03` + `audit_logs_default`).
- **Standalone DDL (`backend/sql/001_create_ccrm_schema.sql`)**:
  - Identical PostgreSQL 16 schema script executed in pgAdmin 4 against the local `ccrm` database.

---

## 4. Security, RBAC, REST Endpoints & Audit Service

### 4.1 Security & RBAC (`backend/app/core/security.py`, `backend/app/core/deps.py`)
- **Password Hashing:** Argon2 via `pwdlib` (`hash_password`, `verify_password`).
- **JWT Tokens:** HS256 token creation (`create_access_token` with `sub`, `role`, `iat`, `exp`) and validation (`decode_access_token`) via `PyJWT`.
- **Route Guards:**
  - `get_current_user`: Validates Bearer JWT and verifies the user exists and `is_active == True`.
  - `require_roles(*allowed_roles)`: Dependency factory enforcing role-based authorization (`403 Forbidden` otherwise).

### 4.2 Implemented API Endpoints
| Method & Path | Access | Behavior |
| :--- | :--- | :--- |
| `GET /health` | Public | Executes `SELECT 1` on PostgreSQL 16 and `PING` on Redis; returns `"ok"` or `"degraded"` (`backend/app/main.py`) |
| `POST /api/v1/auth/login` | Public | OAuth2 password form login; verifies password and active status, updates `last_login_at`, returns Bearer JWT (`backend/app/api/v1/auth.py`) |
| `GET /api/v1/auth/me` | Authenticated | Returns the active user's `UserRead` profile (`backend/app/api/v1/auth.py`) |
| `POST /api/v1/auth/register` | `admin` | Creates a new user (`201 Created`), enforces unique email (`409 Conflict`), records `AuditLog(CREATE)` (`backend/app/api/v1/auth.py`) |
| `GET /api/v1/users` | `admin`, `partnership_manager` | Lists users with `role` and `is_active` filters plus `limit`/`offset` pagination (`backend/app/api/v1/users.py`) |
| `PATCH /api/v1/users/{user_id}` | `admin` | Partially updates `full_name`, `role`, `region_scope`, or `is_active` (`404` if missing), records `{before, after}` diff in `audit_logs` (`backend/app/api/v1/users.py`) |

### 4.3 Reusable Audit Service (`backend/app/services/audit.py`)
- `record_audit_log(...)` appends immutable `AuditLog` entries inside the active SQLAlchemy transaction with `actor_id`, `entity_type`, `entity_id`, `action`, `diff_payload`, and optional client `ip_address`.

---

## 5. Operational Scripts & Automated Test Coverage

### 5.1 Database Verification & Seed Scripts
- **`backend/app/scripts/verify_db.py`**: Checks `pg_tables` in the `public` schema for all 16 expected tables and verifies Redis connectivity.
- **`backend/app/scripts/seed.py`**: Idempotently seeds an initial admin (`admin@ccrm.org`), sample strategic college (`IITM-001`), CSE department, primary TPO contact, active MoU (`CCRM-MOU-2026-0001`), and deliverable.

### 5.2 Automated Verification (`backend/tests/`)
Executed via `.\.venv\Scripts\python.exe -m pytest -v` (**8 passed in 2.04s**):
- **`test_schema_foundation.py` (5 tests):**
  1. Verifies all 16 expected tables are registered in `Base.metadata`.
  2. Verifies `audit_logs` `RANGE (created_at)` partitioning, `GIN` indexes, and partial unique indexes on contacts and students.
  3. Verifies Alembic script directory resolves head `0001_initial_ccrm_schema`.
  4. Verifies Argon2 password hashing and JWT token roundtrip.
  5. Verifies FastAPI boots and exposes `/health` and `/api/v1/*` routes in `/openapi.json`.
- **`test_day1_auth_rbac.py` (3 tests, using an in-memory `_FakeAsyncSession` stub and monkeypatched `ping_redis`):**
  1. Tests `/health` returning `"ok"` and `"degraded"` states.
  2. Tests login (`200`), `/auth/me` (`200`), bad password (`401`), and inactive user (`403`).
  3. Tests RBAC enforcement (`403` for non-admin), user registration (`201`) + `CREATE` audit log, duplicate email (`409`), user listing (`200`), and user update (`200`) + `UPDATE` `{before, after}` audit diff.
