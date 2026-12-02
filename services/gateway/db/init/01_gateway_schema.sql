-- Gateway PostgreSQL schema (5 tables: users, sessions, jobs, outbox_events, processed_events
-- + alembic_version). Generated with: alembic upgrade head --sql (gateway/migrations).
-- Mounted at /docker-entrypoint-initdb.d: PostgreSQL runs it once, when the data volume is created.
-- Existing volume: apply once with
--   docker compose exec -T postgres sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < gateway/db/init/01_gateway_schema.sql
-- Regenerate after adding a migration; do not edit by hand.

BEGIN;

CREATE TABLE alembic_version (
    version_num VARCHAR(32) NOT NULL, 
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);

-- Running upgrade  -> d24cdd3e9504

CREATE TABLE users (
    id UUID NOT NULL, 
    email VARCHAR(320) NOT NULL, 
    password_hash VARCHAR(255) NOT NULL, 
    is_active BOOLEAN DEFAULT true NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_users PRIMARY KEY (id), 
    CONSTRAINT uq_users_email UNIQUE (email)
);

CREATE TABLE sessions (
    id UUID NOT NULL, 
    user_id UUID NOT NULL, 
    token_hash VARCHAR(64) NOT NULL, 
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    revoked_at TIMESTAMP WITH TIME ZONE, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_sessions PRIMARY KEY (id), 
    CONSTRAINT fk_sessions_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
    CONSTRAINT uq_sessions_token_hash UNIQUE (token_hash)
);

CREATE INDEX ix_sessions_user_id ON sessions (user_id);

CREATE TABLE jobs (
    id UUID NOT NULL, 
    user_id UUID NOT NULL, 
    render_type VARCHAR(32) NOT NULL, 
    audio_filename VARCHAR(255) NOT NULL, 
    status VARCHAR(20) DEFAULT 'QUEUED' NOT NULL, 
    stage VARCHAR(20) DEFAULT 'QUEUED' NOT NULL, 
    email_status VARCHAR(20) DEFAULT 'PENDING' NOT NULL, 
    error_code VARCHAR(100), 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    completed_at TIMESTAMP WITH TIME ZONE, 
    CONSTRAINT pk_jobs PRIMARY KEY (id), 
    CONSTRAINT ck_jobs_render_type_allowed CHECK (render_type IN ('course', 'discussion')), 
    CONSTRAINT ck_jobs_status_allowed CHECK (status IN ('QUEUED', 'PROCESSING', 'SUCCEEDED', 'FAILED')), 
    CONSTRAINT ck_jobs_stage_allowed CHECK (stage IN ('QUEUED', 'TRANSCRIBING', 'RENDERING', 'COMPLETED')), 
    CONSTRAINT ck_jobs_email_status_allowed CHECK (email_status IN ('PENDING', 'SENDING', 'SENT', 'FAILED')), 
    CONSTRAINT fk_jobs_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE RESTRICT
);

CREATE INDEX ix_jobs_user_id ON jobs (user_id);

CREATE TABLE outbox_events (
    event_id UUID NOT NULL, 
    job_id UUID NOT NULL, 
    event_type VARCHAR(50) DEFAULT 'audio.ready' NOT NULL, 
    payload JSONB NOT NULL, 
    attempt_count INTEGER DEFAULT '0' NOT NULL, 
    next_attempt_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    last_error VARCHAR(255), 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    published_at TIMESTAMP WITH TIME ZONE, 
    CONSTRAINT pk_outbox_events PRIMARY KEY (event_id), 
    CONSTRAINT ck_outbox_events_event_type_allowed CHECK (event_type = 'audio.ready'), 
    CONSTRAINT ck_outbox_events_attempt_count_nonnegative CHECK (attempt_count >= 0), 
    CONSTRAINT fk_outbox_events_job_id_jobs FOREIGN KEY(job_id) REFERENCES jobs (id) ON DELETE CASCADE
);

CREATE INDEX ix_outbox_events_job_id ON outbox_events (job_id);

CREATE INDEX ix_outbox_events_pending ON outbox_events (published_at, next_attempt_at);

CREATE TABLE processed_events (
    event_id UUID NOT NULL, 
    job_id UUID NOT NULL, 
    event_type VARCHAR(50) NOT NULL, 
    processed_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_processed_events PRIMARY KEY (event_id), 
    CONSTRAINT ck_processed_events_event_type_allowed CHECK (event_type IN ('job.status', 'transcript.ready', 'document.ready')), 
    CONSTRAINT fk_processed_events_job_id_jobs FOREIGN KEY(job_id) REFERENCES jobs (id) ON DELETE CASCADE
);

CREATE INDEX ix_processed_events_job_id ON processed_events (job_id);

INSERT INTO alembic_version (version_num) VALUES ('d24cdd3e9504') RETURNING alembic_version.version_num;

-- Running upgrade d24cdd3e9504 -> 60b2e346bd0f

ALTER TABLE users ADD COLUMN full_name VARCHAR(120);

UPDATE alembic_version SET version_num='60b2e346bd0f' WHERE alembic_version.version_num = 'd24cdd3e9504';

-- Running upgrade 60b2e346bd0f -> 970a1d903dfe

ALTER TABLE jobs ADD COLUMN stage_started_at TIMESTAMP WITH TIME ZONE;

ALTER TABLE jobs ADD COLUMN email_attempts INTEGER DEFAULT '0' NOT NULL;

ALTER TABLE jobs ADD COLUMN email_error_code VARCHAR(100);

ALTER TABLE jobs ADD COLUMN email_claimed_at TIMESTAMP WITH TIME ZONE;

ALTER TABLE jobs ADD COLUMN next_email_retry_at TIMESTAMP WITH TIME ZONE;

ALTER TABLE jobs ADD COLUMN email_sent_at TIMESTAMP WITH TIME ZONE;

ALTER TABLE jobs ADD CONSTRAINT ck_jobs_email_attempts_nonnegative CHECK (email_attempts >= 0);

CREATE INDEX ix_jobs_status_stage ON jobs (status, stage);

CREATE INDEX ix_jobs_email_status ON jobs (email_status);

UPDATE alembic_version SET version_num='970a1d903dfe' WHERE alembic_version.version_num = '60b2e346bd0f';

-- Running upgrade 970a1d903dfe -> 3c6f7b4d2a11

CREATE INDEX ix_jobs_owner_created ON jobs (user_id, created_at);

CREATE INDEX ix_jobs_processing_started ON jobs (stage_started_at) WHERE status = 'PROCESSING';

CREATE INDEX ix_jobs_email_retry ON jobs (next_email_retry_at) WHERE status = 'SUCCEEDED' AND email_status = 'PENDING';

ALTER TABLE outbox_events ADD CONSTRAINT uq_outbox_job_event UNIQUE (job_id, event_type);

CREATE INDEX ix_outbox_due ON outbox_events (next_attempt_at, created_at) WHERE published_at IS NULL;

UPDATE alembic_version SET version_num='3c6f7b4d2a11' WHERE alembic_version.version_num = '970a1d903dfe';

-- Running upgrade 3c6f7b4d2a11 -> 8f2a6c1d4b70

ALTER TABLE jobs ADD COLUMN stage_attempt INTEGER;

ALTER TABLE jobs ADD COLUMN stage_status VARCHAR(20);

ALTER TABLE jobs ADD COLUMN files_cleaned_at TIMESTAMP WITH TIME ZONE;

ALTER TABLE jobs ADD CONSTRAINT ck_jobs_stage_status_allowed CHECK (stage_status IS NULL OR stage_status IN ('STARTED', 'RETRY_PENDING', 'SUCCEEDED', 'FAILED'));

ALTER TABLE jobs ADD CONSTRAINT ck_jobs_stage_attempt_positive CHECK (stage_attempt IS NULL OR stage_attempt >= 1);

CREATE INDEX ix_jobs_cleanup_due ON jobs (email_sent_at) WHERE email_status = 'SENT' AND files_cleaned_at IS NULL;

UPDATE alembic_version SET version_num='8f2a6c1d4b70' WHERE alembic_version.version_num = '3c6f7b4d2a11';

COMMIT;

