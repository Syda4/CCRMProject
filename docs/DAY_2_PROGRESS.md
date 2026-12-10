# Day 2 Progress — Core CRM APIs (Colleges, Contacts, MoUs & Enquiries)

**Target Date:** December 11, 2026  
**Branch:** `day-2/core-crm-mou-enquiry-api` (branched from `day-1/architecture-db-foundation`)

## Planned Deliverables
- [ ] **Colleges & Departments API:** Async CRUD, tier/status filtering, `JSONB` accreditation search (`GIN` index), soft delete.
- [ ] **Institutional Contacts API:** Role categories (`decision_maker`, `tpo`, `hod`, `faculty_coordinator`, `admin`), partial-unique `is_primary` enforcement per college.
- [ ] **MoUs & Deliverables API:** State machine (`draft` → `under_review` → `active` → `expiring_soon` → `expired`/`renewed`/`terminated`), renewal `parent_mou_id` linkage, optimistic locking (`version`), deliverable burn-rate tracking.
- [ ] **Enquiries & Follow-Up Activities API:** SLA assignment (`sla_due_at`), one-click `convert_to_mou` and `convert_to_event`, chronological activity timeline.
- [ ] **Audit Middleware & Tests:** Immutable `audit_logs` diff tracking and Pytest integration suite (including `409 Conflict` tests).
