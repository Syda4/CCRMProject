# Centralized College Corporate Relationship Management System (CCRM) — Architecture, DB Schema & Diagrams

## 1. High-Level Architecture & Stack Plan

| Layer | Technology | Role in CCRM |
| :--- | :--- | :--- |
| **Frontend** | React 19 + TypeScript + Tailwind CSS | Interactive CRM workspace (Kanban enquiry pipeline, MoU renewal radar, college 360° profile, dynamic event form builder, real-time job progress notifications). |
| **API Layer** | FastAPI (Async Python) + OpenAPI | High-concurrency async REST API, Pydantic v2 schema validation, RBAC dependency injection, rate limiting via Redis, auto-generated Swagger/ReDoc docs. |
| **Primary DB** | PostgreSQL 16 | Normalized relational core with `UUID` primary keys, `JSONB` + `GIN` indexes for flexible metadata, and range-partitioned `audit_logs`. |
| **Async / Queue** | Celery + Redis 7 | Scheduled MoU expiry & SLA alerts (Celery Beat), chunked bulk student roster CSV/Excel ingestion, relationship health score recalculation, and Redis caching/pub-sub. |

---

## 2. Relevant Features & Creative Differentiators

### Core CRM Modules
1. **College & Institutional Hierarchy Management**
   - 360° College Profile aggregating campuses/departments, accreditations (NAAC, NBA, NIRF stored in `JSONB`), active MoUs, upcoming events, and full activity history.
   - Institutional Contact Directory categorizing Decision Makers, TPOs (Placement Officers), HoDs, and Faculty Coordinators with primary-contact enforcement and job-change tracking.
2. **MoU Lifecycle & Deliverable Burn-Rate Tracking**
   - Full lifecycle state machine (`draft` → `under_review` → `active` → `expiring_soon` → `expired` / `renewed` / `terminated`) with parent-child linkage for renewals and amendments.
   - Deliverable tracking (e.g., *4 workshops promised, 2 completed*) linked directly to `events` so completing an event automatically increments MoU fulfillment.
3. **Events, Workshops & Dynamic Registration**
   - Supports Workshops, Hackathons, FDPs, Webinars, Guest Lectures, and Campus Drives (`on_campus`, `virtual`, `hybrid`) with optional multi-day / multi-track `event_sessions` and speaker attribution.
   - Dynamic registration form builder (`form_schema` JSONB) and QR/code-based attendance + verifiable certificate codes.
4. **Student Engagement & Batch Roster Pipeline**
   - Bulk CSV/XLSX roster upload offloaded to Celery workers: validates rows, deduplicates by `(college_id, email)` and `(college_id, roll_number)`, tracks progress in `roster_import_jobs`, and generates a downloadable row-level error report.
   - Longitudinal student engagement profile tracking attended workshops, assessment scores, skills, and feedback ratings.
5. **Enquiries & Follow-Up Activity Engine**
   - Unified Enquiry Inbox with source attribution, priority levels, SLA countdown timers, and one-click conversion into an active MoU or Event.
   - Timeline-based Follow-up Activities (`call`, `email`, `meeting`, `campus_visit`, `demo`) with outcomes and automated next-action reminders.

### Creativity, Reliability & Scalability Highlights
- **Automated Relationship Health Score (0–100):** A nightly Celery task computes a weighted score per college from MoU deliverable fulfillment rate, recency of follow-ups, event frequency, and average student feedback NPS—surfacing "at-risk" dormant partnerships before renewal fails.
- **Idempotent MoU, Follow-Up & SLA Alert Engine:** Celery Beat checks expiring MoUs (`90`, `60`, `30`, `7`, `0` days remaining), due follow-up activities (`next_follow_up_at`), and overdue enquiry SLAs, recording MoU dispatches in `mou_alert_logs` with a unique constraint on `(mou_id, alert_threshold_days)` so retries never send duplicate alerts.
- **Enterprise Auditability & Optimistic Locking:** Every mutation writes an immutable diff to a monthly range-partitioned `audit_logs` table, while critical records (`mous`, `enquiries`) carry a `version` integer to prevent lost concurrent edits.

---

## 3. PostgreSQL 16 Database Schema

### 3.1 Identity, Governance & Audit

#### `users`
| Column | Type | Constraints / Default | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK`, default `gen_random_uuid()` | Internal platform user |
| `email` | `VARCHAR(255)` | `UNIQUE`, `NOT NULL` | Login identifier |
| `full_name` | `VARCHAR(150)` | `NOT NULL` | Display name |
| `password_hash` | `TEXT` | `NOT NULL` | Argon2/bcrypt hash |
| `role` | `VARCHAR(30)` | `NOT NULL` | `admin`, `partnership_manager`, `coordinator`, `viewer` |
| `region_scope` | `VARCHAR(100)` | `NULLABLE` | Optional regional/territory scoping |
| `is_active` | `BOOLEAN` | `NOT NULL`, default `true` | Soft disable without breaking FKs |
| `last_login_at` | `TIMESTAMPTZ` | `NULLABLE` | Security tracking |
| `created_at` / `updated_at` | `TIMESTAMPTZ` | `NOT NULL` | Audit timestamps |

#### `audit_logs` *(Partitioned by `RANGE (created_at)` monthly)*
| Column | Type | Constraints / Default | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `NOT NULL` | Composite PK `(id, created_at)` for partitioning |
| `actor_id` | `UUID` | `FK -> users.id`, `NULLABLE` | Null for system/Celery actions |
| `entity_type` | `VARCHAR(50)` | `NOT NULL` | e.g., `mou`, `college`, `enquiry` |
| `entity_id` | `UUID` | `NOT NULL` | Target record ID |
| `action` | `VARCHAR(30)` | `NOT NULL` | `CREATE`, `UPDATE`, `DELETE`, `STATUS_CHANGE`, `EXPORT` |
| `diff_payload` | `JSONB` | `NOT NULL` | `{ "before": {...}, "after": {...} }` |
| `ip_address` | `INET` | `NULLABLE` | Request origin |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL` | Partition key |

---

### 3.2 Colleges, Departments & Institutional Contacts

#### `colleges`
| Column | Type | Constraints / Default | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | |
| `name` | `VARCHAR(255)` | `NOT NULL` | Official institution name |
| `code` | `VARCHAR(50)` | `UNIQUE`, `NOT NULL` | Short institutional / AISHE code |
| `college_type` | `VARCHAR(40)` | `NOT NULL` | `engineering`, `management`, `university`, `arts_science`, `polytechnic` |
| `tier` | `VARCHAR(20)` | `NOT NULL`, default `'prospect'` | `strategic`, `tier_1`, `tier_2`, `prospect` |
| `status` | `VARCHAR(20)` | `NOT NULL`, default `'onboarding'` | `onboarding`, `active`, `dormant`, `blacklisted` |
| `city` / `state` / `country` | `VARCHAR(100)` | `NOT NULL` | Indexed for geo-filtering |
| `website` | `VARCHAR(255)` | `NULLABLE` | |
| `accreditation_meta` | `JSONB` | `NOT NULL`, default `'{}'` | GIN-indexed (`naac_grade`, `nirf_rank`, `nba_accredited`, `autonomous`) |
| `relationship_score` | `SMALLINT` | `CHECK (0..100)`, default `50` | Updated asynchronously by Celery |
| `account_owner_id` | `UUID` | `FK -> users.id`, `NOT NULL` | Primary relationship owner |
| `created_at` / `updated_at` / `deleted_at` | `TIMESTAMPTZ` | `deleted_at NULLABLE` | Soft delete support |

#### `departments`
| Column | Type | Constraints / Default | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | |
| `college_id` | `UUID` | `FK -> colleges.id`, `NOT NULL` | `ON DELETE CASCADE` |
| `name` | `VARCHAR(150)` | `NOT NULL` | Unique per `(college_id, name)` |
| `student_strength` | `INTEGER` | `CHECK (>= 0)` | Total eligible batch size |
| `metadata` | `JSONB` | `NOT NULL`, default `'{}'` | Specializations, lab facilities |

#### `institutional_contacts`
| Column | Type | Constraints / Default | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | |
| `college_id` | `UUID` | `FK -> colleges.id`, `NOT NULL` | |
| `department_id` | `UUID` | `FK -> departments.id`, `NULLABLE` | Null for central roles (Principal, TPO) |
| `full_name` | `VARCHAR(150)` | `NOT NULL` | |
| `designation` | `VARCHAR(120)` | `NOT NULL` | e.g., Dean of Placements, HoD CSE |
| `role_category` | `VARCHAR(40)` | `NOT NULL` | `decision_maker`, `tpo`, `hod`, `faculty_coordinator`, `admin` |
| `email` | `VARCHAR(255)` | `NOT NULL` | Indexed; unique per active `(college_id, email)` |
| `phone` | `VARCHAR(30)` | `NULLABLE` | |
| `linkedin_url` | `VARCHAR(255)` | `NULLABLE` | |
| `is_primary` | `BOOLEAN` | `NOT NULL`, default `false` | Partial unique index: max 1 primary per college |
| `communication_prefs` | `JSONB` | `NOT NULL`, default `'{}'` | Preferred channel, DND hours, timezone |
| `status` | `VARCHAR(30)` | `NOT NULL`, default `'active'` | `active`, `left_institution` |
| `created_at` / `updated_at` / `deleted_at` | `TIMESTAMPTZ` | | |

---

### 3.3 MoUs, Deliverables & Automated Alerts

#### `mous`
| Column | Type | Constraints / Default | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | |
| `college_id` | `UUID` | `FK -> colleges.id`, `NOT NULL` | |
| `parent_mou_id` | `UUID` | `FK -> mous.id`, `NULLABLE` | Links renewal/amendment to prior MoU |
| `mou_number` | `VARCHAR(60)` | `UNIQUE`, `NOT NULL` | e.g., `CCRM-MOU-2026-0042` |
| `title` | `VARCHAR(255)` | `NOT NULL` | |
| `mou_type` | `VARCHAR(40)` | `NOT NULL` | `academic`, `placement`, `training`, `research`, `incubation` |
| `status` | `VARCHAR(30)` | `NOT NULL`, default `'draft'` | `draft`, `under_review`, `active`, `expiring_soon`, `expired`, `renewed`, `terminated` |
| `signed_date` | `DATE` | `NULLABLE` | |
| `effective_date` | `DATE` | `NOT NULL` | |
| `expiry_date` | `DATE` | `NOT NULL` | `CHECK (expiry_date >= effective_date)`; indexed for Celery Beat |
| `auto_renew` | `BOOLEAN` | `NOT NULL`, default `false` | |
| `notice_period_days` | `INTEGER` | `NOT NULL`, default `30` | |
| `document_url` | `TEXT` | `NULLABLE` | Signed PDF object-storage URI |
| `terms_metadata` | `JSONB` | `NOT NULL`, default `'{}'` | Commercial terms, custom clauses, exclusivity flags |
| `owner_id` | `UUID` | `FK -> users.id`, `NOT NULL` | |
| `version` | `INTEGER` | `NOT NULL`, default `1` | Optimistic concurrency control |
| `created_at` / `updated_at` / `deleted_at` | `TIMESTAMPTZ` | | |

#### `mou_deliverables`
| Column | Type | Constraints / Default | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | |
| `mou_id` | `UUID` | `FK -> mous.id`, `NOT NULL` | `ON DELETE CASCADE` |
| `title` | `VARCHAR(200)` | `NOT NULL` | e.g., "Annual Cloud Bootcamp" |
| `deliverable_type` | `VARCHAR(40)` | `NOT NULL` | `workshop`, `internship_seats`, `fdp`, `placement_drive`, `lab_setup` |
| `target_count` | `INTEGER` | `NOT NULL`, `CHECK (> 0)` | Promised quantity |
| `completed_count` | `INTEGER` | `NOT NULL`, default `0` | Incremented when linked events complete |
| `due_date` | `DATE` | `NULLABLE` | |
| `status` | `VARCHAR(30)` | `NOT NULL`, default `'pending'` | `pending`, `in_progress`, `fulfilled`, `overdue` |

#### `mou_alert_logs`
| Column | Type | Constraints / Default | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | |
| `mou_id` | `UUID` | `FK -> mous.id`, `NOT NULL` | |
| `alert_threshold_days` | `INTEGER` | `NOT NULL` | `90`, `60`, `30`, `7`, `0` |
| `sent_at` | `TIMESTAMPTZ` | `NOT NULL` | Unique `(mou_id, alert_threshold_days)` guarantees idempotency |
| `recipients` | `JSONB` | `NOT NULL` | Emails/user IDs notified |
| `celery_task_id` | `VARCHAR(100)` | `NOT NULL` | Traceability |

---

### 3.4 Enquiries & Follow-Up Activities

#### `enquiries`
| Column | Type | Constraints / Default | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | |
| `college_id` | `UUID` | `FK -> colleges.id`, `NULLABLE` | Nullable for brand-new inbound prospects |
| `contact_id` | `UUID` | `FK -> institutional_contacts.id`, `NULLABLE` | |
| `source` | `VARCHAR(40)` | `NOT NULL` | `website`, `referral`, `event`, `cold_outreach`, `inbound_email` |
| `enquiry_type` | `VARCHAR(40)` | `NOT NULL` | `new_partnership`, `workshop_request`, `campus_hiring`, `mou_inquiry` |
| `subject` | `VARCHAR(255)` | `NOT NULL` | |
| `description` | `TEXT` | `NOT NULL` | |
| `priority` | `VARCHAR(20)` | `NOT NULL`, default `'medium'` | `low`, `medium`, `high`, `urgent` |
| `status` | `VARCHAR(30)` | `NOT NULL`, default `'new'` | `new`, `qualified`, `proposal_sent`, `converted`, `lost` |
| `assigned_to` | `UUID` | `FK -> users.id`, `NULLABLE` | |
| `converted_mou_id` | `UUID` | `FK -> mous.id`, `NULLABLE` | Set upon conversion to an MoU |
| `converted_event_id` | `UUID` | `FK -> events.id`, `NULLABLE` | Set upon conversion to a workshop/event |
| `sla_due_at` | `TIMESTAMPTZ` | `NULLABLE` | Indexed for SLA breach worker |
| `custom_fields` | `JSONB` | `NOT NULL`, default `'{}'` | Dynamic intake attributes |
| `version` | `INTEGER` | `NOT NULL`, default `1` | Optimistic lock |
| `created_at` / `updated_at` / `deleted_at` | `TIMESTAMPTZ` | `deleted_at NULLABLE` | Soft delete support |

#### `follow_up_activities`
| Column | Type | Constraints / Default | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | |
| `college_id` | `UUID` | `FK -> colleges.id`, `NOT NULL` | Always anchored to a college for 360° timeline |
| `contact_id` | `UUID` | `FK -> institutional_contacts.id`, `NULLABLE` | |
| `enquiry_id` | `UUID` | `FK -> enquiries.id`, `NULLABLE` | |
| `mou_id` | `UUID` | `FK -> mous.id`, `NULLABLE` | |
| `event_id` | `UUID` | `FK -> events.id`, `NULLABLE` | |
| `activity_type` | `VARCHAR(30)` | `NOT NULL` | `call`, `email`, `meeting`, `campus_visit`, `demo`, `note` |
| `subject` | `VARCHAR(255)` | `NOT NULL` | |
| `notes` | `TEXT` | `NULLABLE` | |
| `outcome` | `VARCHAR(30)` | `NULLABLE` | `positive`, `neutral`, `follow_up_needed`, `no_response` |
| `scheduled_at` | `TIMESTAMPTZ` | `NULLABLE` | |
| `completed_at` | `TIMESTAMPTZ` | `NULLABLE` | |
| `next_follow_up_at` | `TIMESTAMPTZ` | `NULLABLE` | Indexed for daily reminder jobs |
| `status` | `VARCHAR(20)` | `NOT NULL`, default `'scheduled'` | `scheduled`, `completed`, `overdue`, `cancelled` |
| `owner_id` | `UUID` | `FK -> users.id`, `NOT NULL` | |
| `created_at` / `updated_at` / `deleted_at` | `TIMESTAMPTZ` | `deleted_at NULLABLE` | Soft delete support |

---

### 3.5 Events, Workshops & Student Engagements

#### `events`
| Column | Type | Constraints / Default | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | |
| `college_id` | `UUID` | `FK -> colleges.id`, `NOT NULL` | |
| `mou_id` | `UUID` | `FK -> mous.id`, `NULLABLE` | Optional MoU attribution |
| `deliverable_id` | `UUID` | `FK -> mou_deliverables.id`, `NULLABLE` | Auto-credits MoU deliverable on completion |
| `title` | `VARCHAR(255)` | `NOT NULL` | |
| `event_type` | `VARCHAR(40)` | `NOT NULL` | `workshop`, `hackathon`, `webinar`, `guest_lecture`, `fdp`, `recruitment_drive` |
| `mode` | `VARCHAR(20)` | `NOT NULL` | `on_campus`, `virtual`, `hybrid` |
| `venue_or_link` | `TEXT` | `NULLABLE` | Auditorium or meeting URL |
| `start_at` / `end_at` | `TIMESTAMPTZ` | `NOT NULL` | `CHECK (end_at > start_at)` |
| `capacity` | `INTEGER` | `CHECK (> 0)` | Null = unlimited |
| `status` | `VARCHAR(30)` | `NOT NULL`, default `'planned'` | `planned`, `registration_open`, `ongoing`, `completed`, `cancelled` |
| `organizer_id` | `UUID` | `FK -> users.id`, `NOT NULL` | Corporate lead |
| `primary_faculty_id` | `UUID` | `FK -> institutional_contacts.id`, `NULLABLE` | College coordinator |
| `form_schema` | `JSONB` | `NOT NULL`, default `'[]'` | Custom registration questions |
| `feedback_summary` | `JSONB` | `NOT NULL`, default `'{}'` | Materialized `{ "avg_rating": 4.7, "nps": 62, "responses": 140 }` |
| `created_at` / `updated_at` / `deleted_at` | `TIMESTAMPTZ` | `deleted_at NULLABLE` | Soft delete support |

#### `event_sessions`
| Column | Type | Constraints / Default | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | |
| `event_id` | `UUID` | `FK -> events.id`, `NOT NULL` | `ON DELETE CASCADE` |
| `title` | `VARCHAR(200)` | `NOT NULL` | Track/session title |
| `speaker_name` | `VARCHAR(150)` | `NULLABLE` | Corporate/external trainer or faculty |
| `speaker_affiliation` | `VARCHAR(150)` | `NULLABLE` | Company or department |
| `track_name` | `VARCHAR(100)` | `NULLABLE` | e.g., `Track A - Cloud`, `Main Stage` |
| `session_start` / `session_end` | `TIMESTAMPTZ` | `NOT NULL` | `CHECK (session_end > session_start)` |
| `metadata` | `JSONB` | `NOT NULL`, default `'{}'` | Slide links, room details |

#### `students`
| Column | Type | Constraints / Default | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | |
| `college_id` | `UUID` | `FK -> colleges.id`, `NOT NULL` | |
| `department_id` | `UUID` | `FK -> departments.id`, `NULLABLE` | |
| `roll_number` | `VARCHAR(60)` | `NOT NULL` | Partial unique on `(college_id, roll_number) WHERE deleted_at IS NULL` |
| `full_name` | `VARCHAR(150)` | `NOT NULL` | |
| `email` | `VARCHAR(255)` | `NOT NULL` | Partial unique on `(college_id, email) WHERE deleted_at IS NULL` |
| `phone` | `VARCHAR(30)` | `NULLABLE` | |
| `graduation_year` | `SMALLINT` | `NOT NULL` | e.g., `2027` |
| `cgpa` | `NUMERIC(4,2)` | `CHECK (0.00..10.00)` | |
| `skills` | `JSONB` | `NOT NULL`, default `'[]'` | GIN-indexed array (`["Python", "FastAPI", "SQL"]`) |
| `profile_meta` | `JSONB` | `NOT NULL`, default `'{}'` | GitHub, LinkedIn, resume URI |
| `created_at` / `updated_at` / `deleted_at` | `TIMESTAMPTZ` | `deleted_at NULLABLE` | Soft delete support |

#### `student_engagements`
| Column | Type | Constraints / Default | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | |
| `student_id` | `UUID` | `FK -> students.id`, `NOT NULL` | |
| `event_id` | `UUID` | `FK -> events.id`, `NOT NULL` | Unique `(student_id, event_id)` prevents duplicate signups |
| `registration_status` | `VARCHAR(30)` | `NOT NULL`, default `'registered'` | `registered`, `waitlisted`, `attended`, `absent`, `certified` |
| `attendance_marked_at` | `TIMESTAMPTZ` | `NULLABLE` | |
| `assessment_score` | `NUMERIC(5,2)` | `NULLABLE` | Hackathon/quiz score |
| `feedback_rating` | `SMALLINT` | `CHECK (1..5)` | |
| `feedback_comment` | `TEXT` | `NULLABLE` | |
| `submission_answers` | `JSONB` | `NOT NULL`, default `'{}'` | Answers matching `events.form_schema` |
| `certificate_code` | `VARCHAR(64)` | `UNIQUE`, `NULLABLE` | Public verification token |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL` | |

---

### 3.6 Background Jobs & Notifications

#### `roster_import_jobs`
| Column | Type | Constraints / Default | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | |
| `college_id` | `UUID` | `FK -> colleges.id`, `NOT NULL` | |
| `event_id` | `UUID` | `FK -> events.id`, `NULLABLE` | Optional auto-registration into event |
| `uploaded_by` | `UUID` | `FK -> users.id`, `NOT NULL` | |
| `celery_task_id` | `VARCHAR(100)` | `UNIQUE`, `NOT NULL` | |
| `file_url` | `TEXT` | `NOT NULL` | Uploaded CSV/XLSX path |
| `status` | `VARCHAR(30)` | `NOT NULL` | `queued`, `processing`, `completed`, `partial_failure`, `failed` |
| `total_rows` / `success_rows` / `failed_rows` | `INTEGER` | `NOT NULL`, default `0` | Progress counters |
| `error_report` | `JSONB` | `NOT NULL`, default `'[]'` | `[{ "row": 14, "reason": "Invalid email" }]` |
| `created_at` / `completed_at` | `TIMESTAMPTZ` | | |

#### `notifications`
| Column | Type | Constraints / Default | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | |
| `user_id` | `UUID` | `FK -> users.id`, `NOT NULL` | |
| `category` | `VARCHAR(40)` | `NOT NULL` | `mou_expiry`, `follow_up_due`, `enquiry_sla`, `import_complete` |
| `title` | `VARCHAR(200)` | `NOT NULL` | |
| `message` | `TEXT` | `NOT NULL` | |
| `entity_ref` | `JSONB` | `NOT NULL` | `{ "type": "mou", "id": "..." }` for deep-linking |
| `is_read` | `BOOLEAN` | `NOT NULL`, default `false` | Partial index on `(user_id) WHERE is_read = false` |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL` | |

### Key Indexing Strategy
- **GIN Indexes** on `colleges.accreditation_meta`, `students.skills` (`jsonb_path_ops`), and `audit_logs.diff_payload`.
- **Partial Indexes** on `mous(expiry_date) WHERE status IN ('active', 'expiring_soon')`, `institutional_contacts(college_id) WHERE is_primary = true`, and `notifications(user_id, created_at DESC) WHERE is_read = false`.
- **Composite B-Tree Indexes** on `follow_up_activities(owner_id, status, next_follow_up_at)` and `enquiries(status, assigned_to, sla_due_at)` for sub-10ms dashboard queries.

---

## 4. Entity-Relationship (ER) Diagram

```mermaid
erDiagram
    USERS ||--o{ COLLEGES : "owns account"
    USERS ||--o{ MOUS : "manages"
    USERS ||--o{ ENQUIRIES : "assigned to"
    USERS ||--o{ FOLLOW_UP_ACTIVITIES : "executes"
    USERS ||--o{ EVENTS : "organizes"
    USERS ||--o{ ROSTER_IMPORT_JOBS : "uploads"
    USERS ||--o{ NOTIFICATIONS : "receives"
    USERS ||--o{ AUDIT_LOGS : "triggers"

    COLLEGES ||--o{ DEPARTMENTS : "contains"
    COLLEGES ||--o{ INSTITUTIONAL_CONTACTS : "employs"
    COLLEGES ||--o{ MOUS : "signs"
    COLLEGES ||--o{ ENQUIRIES : "associated with"
    COLLEGES ||--o{ FOLLOW_UP_ACTIVITIES : "anchored to"
    COLLEGES ||--o{ EVENTS : "hosts"
    COLLEGES ||--o{ STUDENTS : "enrolls"
    COLLEGES ||--o{ ROSTER_IMPORT_JOBS : "targets"

    DEPARTMENTS ||--o{ INSTITUTIONAL_CONTACTS : "affiliated with"
    DEPARTMENTS ||--o{ STUDENTS : "belongs to"

    INSTITUTIONAL_CONTACTS ||--o{ ENQUIRIES : "initiates"
    INSTITUTIONAL_CONTACTS ||--o{ FOLLOW_UP_ACTIVITIES : "participates in"
    INSTITUTIONAL_CONTACTS ||--o{ EVENTS : "coordinates"

    MOUS ||--o| MOUS : "renewed from"
    MOUS ||--o{ MOU_DELIVERABLES : "defines"
    MOUS ||--o{ MOU_ALERT_LOGS : "records alerts"
    MOUS ||--o{ EVENTS : "governs"
    MOUS ||--o{ FOLLOW_UP_ACTIVITIES : "tracks"

    MOU_DELIVERABLES ||--o{ EVENTS : "fulfilled by"
    ENQUIRIES ||--o| MOUS : "converts to"
    ENQUIRIES ||--o| EVENTS : "converts to"
    ENQUIRIES ||--o{ FOLLOW_UP_ACTIVITIES : "logs"

    EVENTS ||--o{ EVENT_SESSIONS : "schedules"
    EVENTS ||--o{ STUDENT_ENGAGEMENTS : "tracks"
    EVENTS ||--o{ FOLLOW_UP_ACTIVITIES : "references"
    EVENTS ||--o{ ROSTER_IMPORT_JOBS : "auto-enrolls"
    STUDENTS ||--o{ STUDENT_ENGAGEMENTS : "participates in"

    USERS {
        uuid id PK
        string email UK
        string full_name
        string role
        boolean is_active
    }

    COLLEGES {
        uuid id PK
        string code UK
        string name
        string tier
        string status
        smallint relationship_score
        jsonb accreditation_meta
        uuid account_owner_id FK
    }

    DEPARTMENTS {
        uuid id PK
        uuid college_id FK
        string name
        int student_strength
    }

    INSTITUTIONAL_CONTACTS {
        uuid id PK
        uuid college_id FK
        uuid department_id FK
        string full_name
        string role_category
        string email
        boolean is_primary
    }

    MOUS {
        uuid id PK
        uuid college_id FK
        uuid parent_mou_id FK
        string mou_number UK
        string status
        date effective_date
        date expiry_date
        jsonb terms_metadata
        int version
    }

    MOU_DELIVERABLES {
        uuid id PK
        uuid mou_id FK
        string deliverable_type
        int target_count
        int completed_count
        string status
    }

    MOU_ALERT_LOGS {
        uuid id PK
        uuid mou_id FK
        int alert_threshold_days
        datetime sent_at
    }

    ENQUIRIES {
        uuid id PK
        uuid college_id FK
        uuid contact_id FK
        uuid assigned_to FK
        uuid converted_mou_id FK
        uuid converted_event_id FK
        string status
        string priority
        datetime sla_due_at
    }

    FOLLOW_UP_ACTIVITIES {
        uuid id PK
        uuid college_id FK
        uuid contact_id FK
        uuid enquiry_id FK
        uuid mou_id FK
        uuid event_id FK
        string activity_type
        datetime next_follow_up_at
        string status
    }

    EVENTS {
        uuid id PK
        uuid college_id FK
        uuid mou_id FK
        uuid deliverable_id FK
        string event_type
        datetime start_at
        string status
        jsonb form_schema
    }

    EVENT_SESSIONS {
        uuid id PK
        uuid event_id FK
        string title
        string speaker_name
        datetime session_start
        datetime session_end
    }

    STUDENTS {
        uuid id PK
        uuid college_id FK
        uuid department_id FK
        string roll_number
        string email
        smallint graduation_year
        jsonb skills
    }

    STUDENT_ENGAGEMENTS {
        uuid id PK
        uuid student_id FK
        uuid event_id FK
        string registration_status
        numeric assessment_score
        string certificate_code UK
    }

    ROSTER_IMPORT_JOBS {
        uuid id PK
        uuid college_id FK
        uuid event_id FK
        string celery_task_id UK
        string status
        jsonb error_report
    }

    NOTIFICATIONS {
        uuid id PK
        uuid user_id FK
        string category
        boolean is_read
        jsonb entity_ref
    }

    AUDIT_LOGS {
        uuid id PK
        uuid actor_id FK
        string entity_type
        uuid entity_id
        string action
        jsonb diff_payload
        datetime created_at PK
    }
```

---

## 5. Object-Oriented Class Diagram (Domain, Services & Async Workers)

```mermaid
classDiagram
    class BaseEntity {
        <<abstract>>
        +UUID id
        +datetime created_at
        +datetime updated_at
        +datetime deleted_at
        +soft_delete() void
    }

    class User {
        +string email
        +string full_name
        +UserRole role
        +bool is_active
        +has_permission(action: string) bool
    }

    class College {
        +string name
        +string code
        +CollegeTier tier
        +CollegeStatus status
        +int relationship_score
        +dict accreditation_meta
        +add_department(dept: Department) void
        +set_primary_contact(contact: InstitutionalContact) void
        +update_health_score(score: int) void
    }

    class Department {
        +string name
        +int student_strength
        +dict metadata
    }

    class InstitutionalContact {
        +string full_name
        +string designation
        +ContactRole role_category
        +string email
        +bool is_primary
        +mark_departed() void
    }

    class MoU {
        +string mou_number
        +MoUType mou_type
        +MoUStatus status
        +date effective_date
        +date expiry_date
        +bool auto_renew
        +int version
        +dict terms_metadata
        +days_until_expiry() int
        +renew(new_expiry: date) MoU
        +transition_status(next_status: MoUStatus) void
    }

    class MoUDeliverable {
        +string title
        +DeliverableType deliverable_type
        +int target_count
        +int completed_count
        +record_progress(units: int) void
        +completion_ratio() float
    }

    class MoUAlertLog {
        +UUID id
        +int alert_threshold_days
        +datetime sent_at
        +list~string~ recipients
        +string celery_task_id
    }

    class Enquiry {
        +EnquirySource source
        +EnquiryType enquiry_type
        +Priority priority
        +EnquiryStatus status
        +datetime sla_due_at
        +UUID converted_mou_id
        +UUID converted_event_id
        +int version
        +assign(user: User) void
        +is_sla_breached() bool
        +convert_to_mou(terms: dict) MoU
        +convert_to_event(event_data: dict) Event
    }

    class FollowUpActivity {
        +ActivityType activity_type
        +string subject
        +ActivityOutcome outcome
        +datetime scheduled_at
        +datetime next_follow_up_at
        +complete(outcome: ActivityOutcome, notes: string) void
    }

    class Event {
        +string title
        +EventType event_type
        +EventMode mode
        +datetime start_at
        +datetime end_at
        +int capacity
        +EventStatus status
        +list~dict~ form_schema
        +open_registration() void
        +add_session(session: EventSession) void
        +complete_and_credit_deliverable() void
    }

    class EventSession {
        +UUID id
        +string title
        +string speaker_name
        +string speaker_affiliation
        +string track_name
        +datetime session_start
        +datetime session_end
    }

    class Student {
        +string roll_number
        +string full_name
        +string email
        +int graduation_year
        +float cgpa
        +list~string~ skills
    }

    class StudentEngagement {
        +RegistrationStatus registration_status
        +float assessment_score
        +int feedback_rating
        +string certificate_code
        +mark_attended() void
        +issue_certificate() string
    }

    class RosterImportJob {
        +UUID id
        +string celery_task_id
        +JobStatus status
        +int total_rows
        +int success_rows
        +int failed_rows
        +list~dict~ error_report
        +mark_completed(summary: dict) void
    }

    class Notification {
        +UUID id
        +NotificationCategory category
        +string title
        +string message
        +dict entity_ref
        +bool is_read
        +mark_read() void
    }

    class AuditLog {
        +UUID id
        +string entity_type
        +UUID entity_id
        +AuditAction action
        +dict diff_payload
        +datetime created_at
    }

    class MoULifecycleService {
        +create_mou(data: dict, actor: User) MoU
        +renew_mou(mou_id: UUID, actor: User) MoU
        +scan_expiring_mous(thresholds: list~int~) int
    }

    class RelationshipScoringService {
        +compute_college_score(college_id: UUID) int
        +recalculate_all_active() void
    }

    class RosterIngestionService {
        +enqueue_upload(college_id: UUID, file_url: string, event_id: UUID) RosterImportJob
        +process_csv_chunks(job_id: UUID, chunk_size: int) void
    }

    class CeleryWorkerTasks {
        <<async_tasks>>
        +task_check_mou_expiries() void
        +task_check_enquiry_slas() void
        +task_send_follow_up_reminders() void
        +task_process_roster_import(job_id: UUID) void
        +task_refresh_health_scores() void
    }

    BaseEntity <|-- College
    BaseEntity <|-- InstitutionalContact
    BaseEntity <|-- MoU
    BaseEntity <|-- Enquiry
    BaseEntity <|-- FollowUpActivity
    BaseEntity <|-- Event
    BaseEntity <|-- Student

    User "1" --> "0..*" College : owns_account
    User "1" --> "0..*" MoU : manages
    User "1" --> "0..*" Enquiry : assigned_to
    User "1" --> "0..*" FollowUpActivity : executes
    User "1" --> "0..*" Event : organizes
    User "1" --> "0..*" RosterImportJob : uploads
    User "1" --> "0..*" Notification : receives
    User "0..1" --> "0..*" AuditLog : triggers

    College "1" *-- "0..*" Department : contains
    College "1" *-- "0..*" InstitutionalContact : has
    College "1" *-- "0..*" MoU : holds
    College "1" o-- "0..*" Student : enrolls
    College "1" o-- "0..*" FollowUpActivity : timeline
    College "1" o-- "0..*" RosterImportJob : target_college

    MoU "1" *-- "1..*" MoUDeliverable : specifies
    MoU "1" *-- "0..*" MoUAlertLog : records_alerts
    MoU "0..1" <-- "0..1" MoU : parent_mou
    MoU "1" o-- "0..*" Event : sponsors
    MoUDeliverable "1" o-- "0..*" Event : fulfilled_by

    Enquiry "0..*" --> "0..1" College : targets
    Enquiry "0..1" ..> "0..1" MoU : converts_into
    Enquiry "0..1" ..> "0..1" Event : converts_into
    Enquiry "1" o-- "0..*" FollowUpActivity : tracked_by

    Event "1" *-- "0..*" EventSession : schedules
    Event "1" *-- "0..*" StudentEngagement : records
    Event "0..1" o-- "0..*" RosterImportJob : auto_enrolls
    Student "1" *-- "0..*" StudentEngagement : participates

    MoULifecycleService ..> MoU : manages
    MoULifecycleService ..> MoUAlertLog : logs
    RelationshipScoringService ..> College : updates
    RosterIngestionService ..> RosterImportJob : creates
    RosterIngestionService ..> Student : upserts
    CeleryWorkerTasks ..> MoULifecycleService : invokes
    CeleryWorkerTasks ..> RelationshipScoringService : invokes
    CeleryWorkerTasks ..> RosterIngestionService : invokes
    CeleryWorkerTasks ..> Notification : dispatches
```

---

## 6. Scalability & Reliability Execution Plan

1. **Database & Connection Scaling:** Use async SQLAlchemy 2.0 + `asyncpg` behind PgBouncer transaction pooling; keep read-heavy analytics (`relationship_score`, `feedback_summary`) pre-materialized via Celery so CRM dashboards load without heavy `JOIN` aggregations.
2. **Redis 7 Multi-Role Usage:** Separate Redis logical DBs/namespaces for (a) Celery broker/result backend, (b) FastAPI response & dashboard KPI caching with short TTLs + event-driven invalidation, and (c) sliding-window API rate limiting.
3. **Resilient Background Processing:** Configure Celery with `acks_late=True`, exponential backoff retries, dead-letter logging on max retries, and idempotency keys (`mou_alert_logs`, `certificate_code`, unique `(student_id, event_id)`) so worker restarts never corrupt data or double-notify stakeholders.
4. **Frontend UX Responsiveness:** Use React 19 optimistic updates for follow-up status toggles, a client cache synced with SSE/polling on `roster_import_jobs` status, and strict TypeScript contracts generated directly from FastAPI's OpenAPI schema.
