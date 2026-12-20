CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 1. Core accounts
CREATE TABLE IF NOT EXISTS users (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email         TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    full_name     TEXT NOT NULL,
    role          TEXT NOT NULL DEFAULT 'worker'
                  CHECK (role IN ('worker', 'manager', 'admin')),
    timezone      TEXT NOT NULL DEFAULT 'UTC',
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 2. Projects / contracts being tracked
CREATE TABLE IF NOT EXISTS projects (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name          TEXT NOT NULL,
    client_name   TEXT,
    hourly_rate   NUMERIC(10, 2) DEFAULT 0.00,
    is_active     BOOLEAN NOT NULL DEFAULT TRUE,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 3. Registered desktop machines
CREATE TABLE IF NOT EXISTS devices (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id       UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    device_name   TEXT NOT NULL,
    os_platform   TEXT NOT NULL CHECK (os_platform IN ('windows', 'macos', 'linux')),
    app_version   TEXT NOT NULL DEFAULT '0.1.0',
    last_seen_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 4. High-level clock-in / clock-out sessions
CREATE TABLE IF NOT EXISTS work_sessions (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id       UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    project_id    UUID NOT NULL REFERENCES projects(id),
    device_id     UUID NOT NULL REFERENCES devices(id),
    started_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    ended_at      TIMESTAMPTZ,
    status        TEXT NOT NULL DEFAULT 'active'
                  CHECK (status IN ('active', 'completed', 'abandoned'))
);

-- 5. Atomic 10-minute work blocks (core Work Diary unit)
CREATE TABLE IF NOT EXISTS time_segments (
    id                 UUID PRIMARY KEY,
    session_id         UUID NOT NULL REFERENCES work_sessions(id) ON DELETE CASCADE,
    user_id            UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    project_id         UUID NOT NULL REFERENCES projects(id),
    segment_start      TIMESTAMPTZ NOT NULL,
    memo               TEXT DEFAULT '',
    active_app         TEXT,
    window_title       TEXT,
    active_minutes     SMALLINT NOT NULL CHECK (active_minutes BETWEEN 0 AND 10),
    duration_minutes SMALLINT NOT NULL DEFAULT 10 CHECK (duration_minutes BETWEEN 1 AND 10),
    minute_activity    JSONB NOT NULL,
    status             TEXT NOT NULL DEFAULT 'valid'
                       CHECK (status IN ('valid', 'deleted_by_user', 'idle_removed')),
    client_created_at  TIMESTAMPTZ NOT NULL,
    server_received_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, segment_start)
);

-- 6. Screenshot metadata (binary WebP files live in MinIO / Cloudflare R2)
CREATE TABLE IF NOT EXISTS screenshots (
    id              UUID PRIMARY KEY,
    segment_id      UUID NOT NULL REFERENCES time_segments(id) ON DELETE CASCADE,
    monitor_index   SMALLINT NOT NULL DEFAULT 0,
    storage_key     TEXT NOT NULL,
    thumb_key       TEXT NOT NULL,
    width           INT NOT NULL,
    height          INT NOT NULL,
    file_size_bytes INT NOT NULL,
    captured_at     TIMESTAMPTZ NOT NULL,
    upload_status   TEXT NOT NULL DEFAULT 'pending'
                    CHECK (upload_status IN ('pending', 'uploaded', 'deleted'))
);

CREATE INDEX IF NOT EXISTS idx_segments_user_time
    ON time_segments (user_id, segment_start DESC);
CREATE INDEX IF NOT EXISTS idx_segments_project_time
    ON time_segments (project_id, segment_start DESC);
CREATE INDEX IF NOT EXISTS idx_screenshots_segment
    ON screenshots (segment_id);
