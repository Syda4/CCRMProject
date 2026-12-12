# CCRM Day 3 Branch — Detailed Functionalities Overview

**Repository:** `Syda4/CCRMProject`  
**Branch:** `day-3/events-roster-celery-workers`  
**Latest Commit:** `e346209` (stacked on `main` / Day 2 merge `03c01b2`)  
**Date:** December 12, 2026  

---

## 1. Executive Summary

The `day-3/events-roster-celery-workers` branch adds the complete **Events & Workshops**, **Student Engagement & Certification**, **Batch Roster Ingestion**, **Automated Alerting & Relationship Scoring**, **In-App Notifications**, and **Celery + Redis 7 Worker/Beat** layer on top of Day 1 and Day 2.

### Recent Commits on `day-3/events-roster-celery-workers`
| Commit | Summary |
| :--- | :--- |
| `03c01b2` | Merged Day 2 (`day-2/core-crm-mou-enquiry-api`) into `main` via PR #2 |
| `806adbe` | Merged `main` into `day-3/events-roster-celery-workers` |
| `e346209` | Implemented Events, Event Sessions, Students, Engagements, Certificates, Roster Import API & worker, MoU/SLA/Follow-up alerts, Health Scoring service, Notifications, Celery Beat config, Docker Compose worker/beat services, and tests |

---

## 2. Events, Workshops, Students & Engagement REST APIs

### 2.1 Events & Multi-Track Sessions (`backend/app/api/v1/events.py`, `backend/app/schemas/event.py`)
| Method & Path | Access | Functionalities |
| :--- | :--- | :--- |
| `GET /api/v1/events` | Authenticated | Paginated list excluding soft-deleted events; filters by `college_id`, `mou_id`, `event_type`, `mode`, and `status` |
| `POST /api/v1/events` | `admin`, `partnership_manager`, `coordinator` | Creates Event (`201`) with optional nested `sessions` (`event_sessions`), dynamic `form_schema` (`JSONB`), and `end_at > start_at` validation |
| `GET /api/v1/events/{event_id}` | Authenticated | Returns `EventDetailRead` including scheduled `sessions` ordered by `session_start` |
| `PATCH /api/v1/events/{event_id}` | `admin`, `partnership_manager`, `coordinator` | Updates event fields/status; **when transitioning to `completed` with a linked `deliverable_id`, automatically increments `mou_deliverables.completed_count += 1` and syncs deliverable status** |
| `POST /api/v1/events/{event_id}/sessions` | `admin`, `partnership_manager`, `coordinator` | Adds speaker/track session (`CHECK session_end > session_start`) |
| `DELETE /api/v1/events/{event_id}` | `admin`, `partnership_manager` | Soft-deletes event (`deleted_at`) and writes `AuditLog(DELETE)` |

### 2.2 Student Directory (`backend/app/api/v1/students.py`, `backend/app/schemas/event.py`)
| Method & Path | Access | Functionalities |
| :--- | :--- | :--- |
| `GET /api/v1/students` | Authenticated | Paginated list of active students; filters by `college_id`, `department_id`, `graduation_year`, `JSONB` `skill` (`@>`), and `q` search (`full_name`, `email`, `roll_number`) |
| `POST /api/v1/students` | `admin`, `partnership_manager`, `coordinator` | Creates student (`201`) enforcing active `(college_id, roll_number)` and `(college_id, email)` uniqueness (`409 Conflict`) |
| `GET / PATCH / DELETE /api/v1/students/{student_id}` | Authenticated / Coordinator+ / PM+ | Retrieves, updates (with audit diff), or soft-deletes student profiles |

### 2.3 Registrations, Attendance, Feedback NPS & Certificates (`backend/app/api/v1/engagements.py`)
| Method & Path | Access | Functionalities |
| :--- | :--- | :--- |
| `GET /api/v1/events/{event_id}/engagements` | Authenticated | Lists all student registrations and engagement metrics for an event |
| `POST /api/v1/events/{event_id}/registrations` | Coordinator+ | Validates required `event.form_schema` answers (`422` if missing), prevents duplicate `(student_id, event_id)` (`409`), and **auto-waitlists** (`waitlisted`) when active seats reach `event.capacity` |
| `PATCH /api/v1/engagements/{engagement_id}/attendance` | Coordinator+ | Marks attendance (`attended`, sets `attendance_marked_at`) and records `assessment_score` |
| `POST /api/v1/engagements/{engagement_id}/feedback` | Authenticated | Records rating (`1..5`) + comment and **recalculates `Event.feedback_summary`** (`avg_rating`, `nps`, `responses`) |
| `POST /api/v1/engagements/{engagement_id}/certificate` | Coordinator+ | Idempotently issues unique `CCRM-...` `certificate_code` after attendance is marked (`422` if not attended) and promotes status to `certified` |
| `GET /api/v1/certificates/{certificate_code}` | Public | Verifies certificate authenticity returning student name, college name, event title, event date, and status (`404` if invalid) |

### 2.4 Batch Roster Upload & Notifications (`backend/app/api/v1/rosters.py`, `backend/app/api/v1/notifications.py`)
| Method & Path | Access | Functionalities |
| :--- | :--- | :--- |
| `POST /api/v1/colleges/{college_id}/roster-imports` | Coordinator+ | Accepts `.csv`, `.xlsx`, or `.xlsm` (`422` otherwise), persists file to `storage/imports/`, creates `RosterImportJob`, dispatches `task_process_roster_import`, returns `202 Accepted` |
| `GET /api/v1/roster-imports/{job_id}` | Authenticated | Returns live `status`, `total_rows`, `success_rows`, `failed_rows`, and row-level `error_report` |
| `GET /api/v1/notifications` | Authenticated | Lists current user's notifications (`unread_only` filter) and `unread_count` |
| `PATCH /api/v1/notifications/{notification_id}/read` | Authenticated | Marks notification as read for the authenticated user |

---

## 3. Domain Services & Celery + Redis 7 Workers

### 3.1 Batch Roster Ingestion Service (`backend/app/services/roster.py`)
- `process_roster_import_job(db, job_id)` supports both CSV (`csv.DictReader`) and Excel (`openpyxl` read-only).
- Validates `roll_number`, `full_name`, `email`, `graduation_year` (`2000..2100`), optional `cgpa` (`0.00..10.00`), and comma-separated `skills`.
- Deduplicates within the uploaded file and upserts against existing active students in `job.college_id`; optionally auto-registers students into `job.event_id`.
- Records row-level errors in `error_report`, sets `completed` / `partial_failure` / `failed`, and creates an `import_complete` notification for the uploader.

### 3.2 Idempotent Alerts & SLA Service (`backend/app/services/alerts.py`)
- **`check_mou_expiries`**: Scans `active`/`expiring_soon` MoUs against `(90, 60, 30, 7, 0)` day thresholds; transitions status (`expiring_soon` when `<= 30d`, `expired` when `< 0d`); guards dispatches with `mou_alert_logs` (`(mou_id, alert_threshold_days)`) so retries never send duplicate notifications.
- **`check_enquiry_slas`**: Flags open enquiries past `sla_due_at` and creates deduplicated `enquiry_sla` notifications for assignees.
- **`send_follow_up_reminders`**: Scans scheduled follow-ups due within 24 hours, marks past-due items `overdue`, and sends deduplicated `follow_up_due` reminders.

### 3.3 Relationship Health Scoring Service (`backend/app/services/scoring.py`)
- `compute_college_health_score` & `refresh_all_college_scores` calculate a `0..100` `relationship_score` per active/onboarding college:
  - **MoU Deliverable Fulfillment (0–40 pts):** Mean `completed_count / target_count` across active/expiring MoUs.
  - **Follow-Up Recency (0–25 pts):** Days since latest completed `FollowUpActivity` (`<=14d`: 25, `<=30d`: 20, `<=60d`: 12, `<=90d`: 6).
  - **Event Cadence (0–20 pts):** Non-cancelled events in last 180 days (`>=3`: 20, `2`: 15, `1`: 10).
  - **Student Feedback Quality (0–15 pts):** Average `Event.feedback_summary.avg_rating` scaled to 15 pts (7 neutral baseline if unrated).

### 3.4 Celery Configuration, Beat Schedule & Docker (`backend/app/workers/`, `docker-compose.yml`)
- **`celery_app.py`**: Configured with Redis broker/backend, `task_acks_late=True`, `task_reject_on_worker_lost=True`, and Beat schedules:
  - `check-mou-expiries-daily` (`01:00 UTC`)
  - `check-enquiry-slas-hourly` (`:15` past every hour)
  - `send-follow-up-reminders-hourly` (`:30` past every hour)
  - `refresh-health-scores-nightly` (`02:00 UTC`)
- **`tasks.py`**: Implements `task_process_roster_import`, `task_check_mou_expiries`, `task_check_enquiry_slas`, `task_send_follow_up_reminders`, and `task_refresh_health_scores` with `autoretry_for=(Exception,)`, `retry_backoff=True`, `max_retries=3`.
- **`docker-compose.yml`**: Added `worker` and `beat` containers alongside `postgres`, `redis`, and `api`.

---

## 4. Automated Test Coverage (`backend/tests/`)

Executed via `.\.venv\Scripts\python.exe -m pytest -v` (**14 passed in 3.93s**):
- **`test_day3_events_celery.py` (3 end-to-end tests):**
  1. `test_events_sessions_deliverable_credit_engagements_and_certificates`: Event + session creation, `JSONB` skill filter, required `form_schema` `422`, capacity auto-waitlist, duplicate `409`, attendance + assessment score, certificate issuance + public verification, feedback NPS/avg recalculation, and MoU deliverable auto-credit on event completion.
  2. `test_roster_import_csv_and_xlsx_pipeline`: `202 Accepted` CSV upload + `process_roster_import_job` partial-failure reporting, auto-enrollment, notification read flow, and `.xlsx` ingestion via `openpyxl`.
  3. `test_celery_alerts_sla_reminders_scoring_and_beat_schedule`: Idempotent MoU expiry alert verification (`1` then `0`), SLA alerts, follow-up overdue transitions, exact `relationship_score == 70` calculation, and Celery task/Beat registration.
- **`test_schema_foundation.py` (5 tests) & `test_day1_auth_rbac.py` (3 tests) & `test_day2_crm_apis.py` (3 tests):** All 11 prior tests remain green with Day 3 endpoints verified in OpenAPI.
