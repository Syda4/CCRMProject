-- =============================================================================
-- CCRM PostgreSQL 16 Initial Schema (16 tables + partitioned audit_logs)
-- Run inside the target database (e.g. ccrm) via pgAdmin 4 Query Tool or psql.
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 1. users
CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email VARCHAR(255) NOT NULL UNIQUE,
    full_name VARCHAR(150) NOT NULL,
    password_hash TEXT NOT NULL,
    role VARCHAR(30) NOT NULL,
    region_scope VARCHAR(100),
    is_active BOOLEAN NOT NULL DEFAULT true,
    last_login_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_users_email ON users (email);

-- 2. colleges
CREATE TABLE IF NOT EXISTS colleges (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(255) NOT NULL,
    code VARCHAR(50) NOT NULL UNIQUE,
    college_type VARCHAR(40) NOT NULL,
    tier VARCHAR(20) NOT NULL DEFAULT 'prospect',
    status VARCHAR(20) NOT NULL DEFAULT 'onboarding',
    city VARCHAR(100) NOT NULL,
    state VARCHAR(100) NOT NULL,
    country VARCHAR(100) NOT NULL,
    website VARCHAR(255),
    accreditation_meta JSONB NOT NULL DEFAULT '{}'::jsonb,
    relationship_score SMALLINT NOT NULL DEFAULT 50,
    account_owner_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ,
    CONSTRAINT ck_colleges_health_score CHECK (relationship_score >= 0 AND relationship_score <= 100)
);
CREATE INDEX IF NOT EXISTS ix_colleges_location ON colleges (country, state, city);
CREATE INDEX IF NOT EXISTS ix_colleges_accreditation_meta_gin ON colleges USING GIN (accreditation_meta);

-- 3. departments
CREATE TABLE IF NOT EXISTS departments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    college_id UUID NOT NULL REFERENCES colleges(id) ON DELETE CASCADE,
    name VARCHAR(150) NOT NULL,
    student_strength INTEGER,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    CONSTRAINT uq_departments_college_name UNIQUE (college_id, name),
    CONSTRAINT ck_departments_strength CHECK (student_strength IS NULL OR student_strength >= 0)
);

-- 4. institutional_contacts
CREATE TABLE IF NOT EXISTS institutional_contacts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    college_id UUID NOT NULL REFERENCES colleges(id) ON DELETE CASCADE,
    department_id UUID REFERENCES departments(id) ON DELETE SET NULL,
    full_name VARCHAR(150) NOT NULL,
    designation VARCHAR(120) NOT NULL,
    role_category VARCHAR(40) NOT NULL,
    email VARCHAR(255) NOT NULL,
    phone VARCHAR(30),
    linkedin_url VARCHAR(255),
    is_primary BOOLEAN NOT NULL DEFAULT false,
    communication_prefs JSONB NOT NULL DEFAULT '{}'::jsonb,
    status VARCHAR(30) NOT NULL DEFAULT 'active',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS ix_institutional_contacts_email ON institutional_contacts (email);
CREATE UNIQUE INDEX IF NOT EXISTS uq_contacts_primary_per_college
    ON institutional_contacts (college_id)
    WHERE is_primary = true AND deleted_at IS NULL;
CREATE UNIQUE INDEX IF NOT EXISTS uq_contacts_active_email_per_college
    ON institutional_contacts (college_id, email)
    WHERE deleted_at IS NULL;

-- 5. mous
CREATE TABLE IF NOT EXISTS mous (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    college_id UUID NOT NULL REFERENCES colleges(id) ON DELETE RESTRICT,
    parent_mou_id UUID REFERENCES mous(id) ON DELETE SET NULL,
    mou_number VARCHAR(60) NOT NULL UNIQUE,
    title VARCHAR(255) NOT NULL,
    mou_type VARCHAR(40) NOT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'draft',
    signed_date DATE,
    effective_date DATE NOT NULL,
    expiry_date DATE NOT NULL,
    auto_renew BOOLEAN NOT NULL DEFAULT false,
    notice_period_days INTEGER NOT NULL DEFAULT 30,
    document_url TEXT,
    terms_metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    owner_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    version INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ,
    CONSTRAINT ck_mous_dates CHECK (expiry_date >= effective_date),
    CONSTRAINT ck_mous_notice_days CHECK (notice_period_days >= 0)
);
CREATE INDEX IF NOT EXISTS ix_mous_active_expiry
    ON mous (expiry_date)
    WHERE status IN ('active', 'expiring_soon') AND deleted_at IS NULL;

-- 6. mou_deliverables
CREATE TABLE IF NOT EXISTS mou_deliverables (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    mou_id UUID NOT NULL REFERENCES mous(id) ON DELETE CASCADE,
    title VARCHAR(200) NOT NULL,
    deliverable_type VARCHAR(40) NOT NULL,
    target_count INTEGER NOT NULL,
    completed_count INTEGER NOT NULL DEFAULT 0,
    due_date DATE,
    status VARCHAR(30) NOT NULL DEFAULT 'pending',
    CONSTRAINT ck_mou_deliverables_target_positive CHECK (target_count > 0),
    CONSTRAINT ck_mou_deliverables_completed_nonneg CHECK (completed_count >= 0)
);

-- 7. mou_alert_logs
CREATE TABLE IF NOT EXISTS mou_alert_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    mou_id UUID NOT NULL REFERENCES mous(id) ON DELETE CASCADE,
    alert_threshold_days INTEGER NOT NULL,
    sent_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    recipients JSONB NOT NULL DEFAULT '[]'::jsonb,
    celery_task_id VARCHAR(100) NOT NULL,
    CONSTRAINT uq_mou_alert_threshold UNIQUE (mou_id, alert_threshold_days)
);

-- 8. events
CREATE TABLE IF NOT EXISTS events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    college_id UUID NOT NULL REFERENCES colleges(id) ON DELETE RESTRICT,
    mou_id UUID REFERENCES mous(id) ON DELETE SET NULL,
    deliverable_id UUID REFERENCES mou_deliverables(id) ON DELETE SET NULL,
    title VARCHAR(255) NOT NULL,
    event_type VARCHAR(40) NOT NULL,
    mode VARCHAR(20) NOT NULL,
    venue_or_link TEXT,
    start_at TIMESTAMPTZ NOT NULL,
    end_at TIMESTAMPTZ NOT NULL,
    capacity INTEGER,
    status VARCHAR(30) NOT NULL DEFAULT 'planned',
    organizer_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    primary_faculty_id UUID REFERENCES institutional_contacts(id) ON DELETE SET NULL,
    form_schema JSONB NOT NULL DEFAULT '[]'::jsonb,
    feedback_summary JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ,
    CONSTRAINT ck_events_window CHECK (end_at > start_at),
    CONSTRAINT ck_events_capacity CHECK (capacity IS NULL OR capacity > 0)
);

-- 9. event_sessions
CREATE TABLE IF NOT EXISTS event_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_id UUID NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    title VARCHAR(200) NOT NULL,
    speaker_name VARCHAR(150),
    speaker_affiliation VARCHAR(150),
    track_name VARCHAR(100),
    session_start TIMESTAMPTZ NOT NULL,
    session_end TIMESTAMPTZ NOT NULL,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    CONSTRAINT ck_event_sessions_window CHECK (session_end > session_start)
);

-- 10. enquiries
CREATE TABLE IF NOT EXISTS enquiries (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    college_id UUID REFERENCES colleges(id) ON DELETE SET NULL,
    contact_id UUID REFERENCES institutional_contacts(id) ON DELETE SET NULL,
    source VARCHAR(40) NOT NULL,
    enquiry_type VARCHAR(40) NOT NULL,
    subject VARCHAR(255) NOT NULL,
    description TEXT NOT NULL,
    priority VARCHAR(20) NOT NULL DEFAULT 'medium',
    status VARCHAR(30) NOT NULL DEFAULT 'new',
    assigned_to UUID REFERENCES users(id) ON DELETE SET NULL,
    converted_mou_id UUID REFERENCES mous(id) ON DELETE SET NULL,
    converted_event_id UUID REFERENCES events(id) ON DELETE SET NULL,
    sla_due_at TIMESTAMPTZ,
    custom_fields JSONB NOT NULL DEFAULT '{}'::jsonb,
    version INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS ix_enquiries_pipeline_sla ON enquiries (status, assigned_to, sla_due_at);

-- 11. follow_up_activities
CREATE TABLE IF NOT EXISTS follow_up_activities (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    college_id UUID NOT NULL REFERENCES colleges(id) ON DELETE CASCADE,
    contact_id UUID REFERENCES institutional_contacts(id) ON DELETE SET NULL,
    enquiry_id UUID REFERENCES enquiries(id) ON DELETE SET NULL,
    mou_id UUID REFERENCES mous(id) ON DELETE SET NULL,
    event_id UUID REFERENCES events(id) ON DELETE SET NULL,
    activity_type VARCHAR(30) NOT NULL,
    subject VARCHAR(255) NOT NULL,
    notes TEXT,
    outcome VARCHAR(30),
    scheduled_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    next_follow_up_at TIMESTAMPTZ,
    status VARCHAR(20) NOT NULL DEFAULT 'scheduled',
    owner_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS ix_follow_up_owner_schedule
    ON follow_up_activities (owner_id, status, next_follow_up_at);

-- 12. students
CREATE TABLE IF NOT EXISTS students (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    college_id UUID NOT NULL REFERENCES colleges(id) ON DELETE RESTRICT,
    department_id UUID REFERENCES departments(id) ON DELETE SET NULL,
    roll_number VARCHAR(60) NOT NULL,
    full_name VARCHAR(150) NOT NULL,
    email VARCHAR(255) NOT NULL,
    phone VARCHAR(30),
    graduation_year SMALLINT NOT NULL,
    cgpa NUMERIC(4,2),
    skills JSONB NOT NULL DEFAULT '[]'::jsonb,
    profile_meta JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ,
    CONSTRAINT ck_students_cgpa CHECK (cgpa IS NULL OR (cgpa >= 0.00 AND cgpa <= 10.00))
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_students_active_roll
    ON students (college_id, roll_number)
    WHERE deleted_at IS NULL;
CREATE UNIQUE INDEX IF NOT EXISTS uq_students_active_email
    ON students (college_id, email)
    WHERE deleted_at IS NULL;
CREATE INDEX IF NOT EXISTS ix_students_skills_gin
    ON students USING GIN (skills jsonb_path_ops);

-- 13. student_engagements
CREATE TABLE IF NOT EXISTS student_engagements (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    student_id UUID NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    event_id UUID NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    registration_status VARCHAR(30) NOT NULL DEFAULT 'registered',
    attendance_marked_at TIMESTAMPTZ,
    assessment_score NUMERIC(5,2),
    feedback_rating SMALLINT,
    feedback_comment TEXT,
    submission_answers JSONB NOT NULL DEFAULT '{}'::jsonb,
    certificate_code VARCHAR(64) UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_student_engagement_event UNIQUE (student_id, event_id),
    CONSTRAINT ck_student_engagements_rating CHECK (feedback_rating IS NULL OR (feedback_rating >= 1 AND feedback_rating <= 5))
);

-- 14. roster_import_jobs
CREATE TABLE IF NOT EXISTS roster_import_jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    college_id UUID NOT NULL REFERENCES colleges(id) ON DELETE CASCADE,
    event_id UUID REFERENCES events(id) ON DELETE SET NULL,
    uploaded_by UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    celery_task_id VARCHAR(100) NOT NULL UNIQUE,
    file_url TEXT NOT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'queued',
    total_rows INTEGER NOT NULL DEFAULT 0,
    success_rows INTEGER NOT NULL DEFAULT 0,
    failed_rows INTEGER NOT NULL DEFAULT 0,
    error_report JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at TIMESTAMPTZ,
    CONSTRAINT ck_roster_jobs_counts CHECK (total_rows >= 0 AND success_rows >= 0 AND failed_rows >= 0)
);

-- 15. notifications
CREATE TABLE IF NOT EXISTS notifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    category VARCHAR(40) NOT NULL,
    title VARCHAR(200) NOT NULL,
    message TEXT NOT NULL,
    entity_ref JSONB NOT NULL DEFAULT '{}'::jsonb,
    is_read BOOLEAN NOT NULL DEFAULT false,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_notifications_unread_user
    ON notifications (user_id, created_at DESC)
    WHERE is_read = false;

-- 16. audit_logs (monthly range partitioned)
CREATE TABLE IF NOT EXISTS audit_logs (
    id UUID NOT NULL DEFAULT gen_random_uuid(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    actor_id UUID REFERENCES users(id) ON DELETE SET NULL,
    entity_type VARCHAR(50) NOT NULL,
    entity_id UUID NOT NULL,
    action VARCHAR(30) NOT NULL,
    diff_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    ip_address INET,
    PRIMARY KEY (id, created_at)
) PARTITION BY RANGE (created_at);

CREATE INDEX IF NOT EXISTS ix_audit_logs_entity ON audit_logs (entity_type, entity_id);
CREATE INDEX IF NOT EXISTS ix_audit_logs_diff_payload_gin ON audit_logs USING GIN (diff_payload);

CREATE TABLE IF NOT EXISTS audit_logs_2026_12
    PARTITION OF audit_logs FOR VALUES FROM ('2026-12-01 00:00:00+00') TO ('2027-01-01 00:00:00+00');
CREATE TABLE IF NOT EXISTS audit_logs_2027_01
    PARTITION OF audit_logs FOR VALUES FROM ('2027-01-01 00:00:00+00') TO ('2027-02-01 00:00:00+00');
CREATE TABLE IF NOT EXISTS audit_logs_2027_02
    PARTITION OF audit_logs FOR VALUES FROM ('2027-02-01 00:00:00+00') TO ('2027-03-01 00:00:00+00');
CREATE TABLE IF NOT EXISTS audit_logs_2027_03
    PARTITION OF audit_logs FOR VALUES FROM ('2027-03-01 00:00:00+00') TO ('2027-04-01 00:00:00+00');
CREATE TABLE IF NOT EXISTS audit_logs_default
    PARTITION OF audit_logs DEFAULT;
