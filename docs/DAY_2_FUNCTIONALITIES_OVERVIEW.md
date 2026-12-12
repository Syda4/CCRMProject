# CCRM Day 2 Branch — Detailed Functionalities Overview

**Repository:** `Syda4/CCRMProject`  
**Branch:** `day-2/core-crm-mou-enquiry-api`  
**Latest Commit:** `ceec68d` (stacked on `main` / Day 1 merge `af022bd`)  
**Date:** December 11, 2026  

---

## 1. Executive Summary

The `day-2/core-crm-mou-enquiry-api` branch implements the complete core CRM domain APIs, business rules, concurrency controls, and audit logging on top of Day 1's PostgreSQL 16 schema and FastAPI RBAC foundation. Every mutation emits structured `{before, after}` diffs into `audit_logs`, enforces role-based access control, supports soft deletes (`deleted_at`), and guards concurrent updates with optimistic version locking (`version`).

### Recent Commits on `day-2/core-crm-mou-enquiry-api`
| Commit | Summary |
| :--- | :--- |
| `af022bd` | Merged Day 1 (`day-1/architecture-db-foundation`) into `main` via PR #1 |
| `220359c` | Merged `main` into `day-2/core-crm-mou-enquiry-api` |
| `ceec68d` | Implemented Colleges, Contacts, MoUs & Deliverables, Enquiries & Conversions, Follow-Up Activities, Audit Log query API, shared helpers, and automated tests |

---

## 2. Shared Services, Concurrency & Validation Helpers

### 2.1 Shared CRUD & Optimistic Locking (`backend/app/services/crud_helpers.py`)
- **`json_safe_value(value)`**: Recursively normalizes `StrEnum`, `datetime`, `date`, `UUID`, and `Decimal` values into JSON-serializable primitives for `audit_logs.diff_payload` (`JSONB`).
- **`get_active_or_404(db, model, record_id, detail)`**: Fetches a record by `id` while automatically filtering `deleted_at IS NULL` on soft-deletable models, raising `404 Not Found` otherwise.
- **`check_and_bump_version(entity, expected_version)`**: Verifies `entity.version == expected_version` (raising `409 Conflict` on stale writes) and increments `entity.version += 1`.
- **`apply_updates_and_diff(entity, updates)`**: Applies partial PATCH payloads and returns `(before, after)` diffs for audit logging.

### 2.2 MoU Lifecycle & Deliverable Rules (`backend/app/services/mou.py`)
- **`ALLOWED_MOU_TRANSITIONS` & `validate_mou_transition(current_status, next_status)`**: Enforces valid state transitions (`draft` → `under_review`/`active`/`terminated`, `active` → `expiring_soon`/`expired`/`renewed`/`terminated`, etc.), raising `422 Unprocessable Content` on illegal transitions (such as `draft` → `renewed`).
- **`sync_deliverable_status(deliverable)`**: Automatically updates `mou_deliverables.status` (`pending` when `0`, `in_progress` when `0 < completed < target`, `fulfilled` when `completed >= target`).

---

## 3. Core CRM Modules & Implemented REST Endpoints

### 3.1 Colleges & Departments (`backend/app/api/v1/colleges.py`, `backend/app/schemas/college.py`)
| Method & Path | Access | Functionalities |
| :--- | :--- | :--- |
| `GET /api/v1/colleges` | Authenticated | Paginated list excluding soft-deleted colleges; filters by `tier`, `status`, `college_type`, `country`, `state`, `city`, `q` (case-insensitive name/code search), and `JSONB` `accreditation_meta` (`naac_grade`) |
| `POST /api/v1/colleges` | `admin`, `partnership_manager` | Creates college (`201 Created`), enforces unique `code` (`409 Conflict`), defaults `account_owner_id` to current user, logs `AuditLog(CREATE)` |
| `GET /api/v1/colleges/{college_id}` | Authenticated | Retrieves active college (`404` if missing or soft-deleted) |
| `PATCH /api/v1/colleges/{college_id}` | `admin`, `partnership_manager` | Partial update with `{before, after}` audit log (`STATUS_CHANGE` if `status` changed, else `UPDATE`) |
| `DELETE /api/v1/colleges/{college_id}` | `admin`, `partnership_manager` | Soft-deletes college (`deleted_at = now()`) and writes `AuditLog(DELETE)` |
| `GET /api/v1/colleges/{college_id}/departments` | Authenticated | Lists departments under an active college ordered by name |
| `POST /api/v1/colleges/{college_id}/departments` | `admin`, `partnership_manager`, `coordinator` | Adds department (`201`), enforces unique `(college_id, name)` (`409 Conflict`), logs `AuditLog(CREATE)` |

### 3.2 Institutional Contacts (`backend/app/api/v1/contacts.py`, `backend/app/schemas/college.py`)
| Method & Path | Access | Functionalities |
| :--- | :--- | :--- |
| `GET /api/v1/colleges/{college_id}/contacts` | Authenticated | Lists active contacts ordered by `is_primary DESC, full_name`, filterable by `role_category` and `status` |
| `POST /api/v1/colleges/{college_id}/contacts` | `admin`, `partnership_manager`, `coordinator` | Creates contact (`201`), enforces unique active email per college (`409`), atomically demotes previous primary contact via `_demote_existing_primary()` when `is_primary=true`, logs `AuditLog(CREATE)` |
| `PATCH /api/v1/contacts/{contact_id}` | `admin`, `partnership_manager`, `coordinator` | Updates contact details, `status` (`active`/`left_institution`), or promotes to `is_primary=true` while demoting prior primary; enforces unique email (`409`) |
| `DELETE /api/v1/contacts/{contact_id}` | `admin`, `partnership_manager` | Soft-deletes contact, clears `is_primary`, and logs `AuditLog(DELETE)` |

### 3.3 MoUs & Deliverables (`backend/app/api/v1/mous.py`, `backend/app/schemas/mou.py`)
| Method & Path | Access | Functionalities |
| :--- | :--- | :--- |
| `GET /api/v1/mous` | Authenticated | Lists active MoUs ordered by `expiry_date ASC`; filters by `college_id`, `status`, `mou_type`, and `expiring_within_days` |
| `POST /api/v1/mous` | `admin`, `partnership_manager` | Creates MoU (`201`) with optional nested `deliverables`, validates `expiry_date >= effective_date` (`422`), enforces unique `mou_number` (`409`), logs `AuditLog(CREATE)` |
| `GET /api/v1/mous/{mou_id}` | Authenticated | Returns full MoU details (`MoUDetailRead`) including attached `deliverables` |
| `PATCH /api/v1/mous/{mou_id}` | `admin`, `partnership_manager` | Validates status transitions and date range **before** bumping optimistic `version` (`409` on stale version), writes `{before, after}` audit diff |
| `POST /api/v1/mous/{mou_id}/renew` | `admin`, `partnership_manager` | Verifies optimistic `version` & transition to `renewed`, marks parent MoU `renewed`, creates linked child MoU (`parent_mou_id = mou_id`, `status = active`) + deliverables (`201`), logs parent & child audit entries |
| `POST /api/v1/mous/{mou_id}/deliverables` | `admin`, `partnership_manager` | Adds a new deliverable target (`target_count > 0`) to an active MoU |
| `PATCH /api/v1/mous/deliverables/{deliverable_id}` | `admin`, `partnership_manager`, `coordinator` | Increments or sets `completed_count`, auto-syncs status (`pending` → `in_progress` → `fulfilled`), logs `AuditLog(UPDATE)` |
| `DELETE /api/v1/mous/{mou_id}` | `admin`, `partnership_manager` | Soft-deletes MoU and writes `AuditLog(DELETE)` |

### 3.4 Enquiries & One-Click Conversions (`backend/app/api/v1/enquiries.py`, `backend/app/schemas/enquiry.py`)
| Method & Path | Access | Functionalities |
| :--- | :--- | :--- |
| `GET /api/v1/enquiries` | Authenticated | Lists active enquiries; filters by `status`, `priority`, `assigned_to`, `college_id`, and `overdue_sla_only` |
| `POST /api/v1/enquiries` | `admin`, `partnership_manager`, `coordinator` | Creates enquiry (`201`) with optional `college_id` / `contact_id`, `sla_due_at`, and `custom_fields` (`JSONB`) |
| `GET /api/v1/enquiries/{enquiry_id}` | Authenticated | Retrieves active enquiry (`404` if missing or soft-deleted) |
| `PATCH /api/v1/enquiries/{enquiry_id}` | `admin`, `partnership_manager`, `coordinator` | Updates enquiry fields with optimistic `version` check (`409` on conflict) and audit logging |
| `POST /api/v1/enquiries/{enquiry_id}/convert-to-mou` | `admin`, `partnership_manager` | Checks `version` & prevents re-conversion (`409`), creates draft `MoU` + deliverables, sets `converted_mou_id` and `status = converted`, logs both `MoU` and `Enquiry` audit events |
| `POST /api/v1/enquiries/{enquiry_id}/convert-to-event` | `admin`, `partnership_manager`, `coordinator` | Checks `version` & prevents re-conversion (`409`), validates `end_at > start_at`, creates planned `Event`, sets `converted_event_id` and `status = converted`, logs audit events |

### 3.5 Follow-Up Activities & Audit Logs (`backend/app/api/v1/activities.py`, `backend/app/api/v1/audit.py`)
| Method & Path | Access | Functionalities |
| :--- | :--- | :--- |
| `GET /api/v1/activities` | Authenticated | Paginated timeline filterable by `college_id`, `owner_id`, `enquiry_id`, `mou_id`, and `status` |
| `POST /api/v1/activities` | `admin`, `partnership_manager`, `coordinator` | Schedules/logs a follow-up activity (`call`, `email`, `meeting`, `campus_visit`, `demo`, `note`) anchored to a college |
| `PATCH /api/v1/activities/{activity_id}/complete` | `admin`, `partnership_manager`, `coordinator` | Marks activity `completed`, records `outcome`, `completed_at`, `notes`, and optional `next_follow_up_at`, writes `AuditLog(STATUS_CHANGE)` |
| `GET /api/v1/audit-logs` | `admin`, `partnership_manager` | Queries immutable `audit_logs` by `entity_type`, `entity_id`, and `action` with pagination |

---

## 4. Automated Test Coverage (`backend/tests/`)

Executed via `.\.venv\Scripts\python.exe -m pytest -v` (**11 passed in 2.76s**):
- **`test_day2_crm_apis.py` (3 end-to-end workflow tests using `_InMemoryAsyncSession`):**
  1. `test_colleges_departments_and_contacts_lifecycle`: RBAC `403` for viewers, college creation + duplicate `409`, `JSONB` `naac_grade` & `q` filtering, department creation + duplicate `409`, single-primary contact demotion/promotion, and soft delete (`404` after delete).
  2. `test_mou_state_machine_optimistic_lock_renewal_and_deliverables`: Invalid transition (`draft` → `renewed`) returning `422` without corrupting `version`, valid activation (`version` 1 → 2), stale version `409 Conflict`, deliverable progress (`pending` → `in_progress` → `fulfilled`), and renewal linking `parent_mou_id` + marking parent `renewed`.
  3. `test_enquiries_conversions_activities_and_audit_logs`: Enquiry creation, stale `version` `409`, `convert-to-mou` + duplicate conversion `409`, `convert-to-event`, follow-up activity creation & completion, and audit log querying (`total >= 6`).
- **`test_schema_foundation.py` (5 tests):** Updated OpenAPI schema check verifying all Day 1 & Day 2 routes are registered.
- **`test_day1_auth_rbac.py` (3 tests):** All Day 1 auth, RBAC, and health tests continue passing.
