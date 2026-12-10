# Day 3 Progress — Events, Student Engagements & Celery Automation

**Target Date:** December 12, 2026  
**Branch:** `day-3/events-roster-celery-workers` (branched from `day-2/core-crm-mou-enquiry-api`)

## Planned Deliverables
- [ ] **Events & Sessions API:** Event lifecycle, multi-track `event_sessions` with speaker metadata, dynamic `form_schema` JSONB validation, auto-crediting `mou_deliverables.completed_count` on event completion.
- [ ] **Student Engagements API:** Student profiles, event registration (`registered`/`waitlisted`), attendance tracking, assessment scores, `feedback_summary` aggregation, and verifiable `certificate_code` generation.
- [ ] **Celery + Redis 7 Workers & Beat Schedules:**
  - `task_process_roster_import`: Chunked CSV/XLSX parsing, deduplication (`(college_id, email)` & `(college_id, roll_number)`), progress updates, and `error_report` JSON.
  - `task_check_mou_expiries`: Idempotent `90/60/30/7/0`-day alerts guarded by `mou_alert_logs`.
  - `task_check_enquiry_slas` & `task_send_follow_up_reminders`.
  - `task_refresh_health_scores`: Nightly `relationship_score` calculation (0–100).
