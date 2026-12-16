-- AERAS PostgreSQL & Supabase Production Schema
-- Compatible with PostgreSQL 14+ and Supabase SQL Editor

CREATE TABLE IF NOT EXISTS emergencies (
    id BIGSERIAL PRIMARY KEY,
    emergency_type TEXT NOT NULL,
    location TEXT NOT NULL,
    latitude DOUBLE PRECISION,
    longitude DOUBLE PRECISION,
    victim_count INTEGER DEFAULT 1,
    severity INTEGER DEFAULT 3,
    medical_risk INTEGER DEFAULT 3,
    urgency INTEGER DEFAULT 3,
    vulnerability INTEGER DEFAULT 0,
    waiting_time INTEGER DEFAULT 0,
    description TEXT DEFAULT '',
    priority_score DOUBLE PRECISION DEFAULT 0,
    classification TEXT DEFAULT 'Medium',
    llm_analysis TEXT DEFAULT '',
    status TEXT DEFAULT 'PENDING',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS resources (
    id BIGSERIAL PRIMARY KEY,
    resource_name TEXT NOT NULL,
    name TEXT,
    resource_type TEXT NOT NULL,
    type TEXT,
    location TEXT DEFAULT 'Base Station',
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    status TEXT DEFAULT 'AVAILABLE',
    speed DOUBLE PRECISION DEFAULT 40,
    capacity INTEGER DEFAULT 10
);

CREATE TABLE IF NOT EXISTS assignments (
    id BIGSERIAL PRIMARY KEY,
    emergency_id BIGINT NOT NULL REFERENCES emergencies(id) ON DELETE CASCADE,
    resource_id BIGINT NOT NULL REFERENCES resources(id) ON DELETE CASCADE,
    distance DOUBLE PRECISION DEFAULT 0.0,
    assignment_cost DOUBLE PRECISION DEFAULT 0.0,
    status TEXT DEFAULT 'ASSIGNED',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS sos_alerts (
    id BIGSERIAL PRIMARY KEY,
    emergency_id BIGINT REFERENCES emergencies(id) ON DELETE CASCADE,
    message TEXT,
    priority TEXT,
    status TEXT DEFAULT 'ACTIVE',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS users (
    id BIGSERIAL PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'user',
    full_name TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- High-concurrency indexes for <500ms batch queries & dispatch updates
CREATE INDEX IF NOT EXISTS idx_emergencies_status_priority
    ON emergencies (status, priority_score DESC, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_resources_status_type
    ON resources (status, resource_type);

CREATE INDEX IF NOT EXISTS idx_assignments_emergency_id
    ON assignments (emergency_id);

CREATE INDEX IF NOT EXISTS idx_assignments_resource_id
    ON assignments (resource_id);

CREATE INDEX IF NOT EXISTS idx_sos_alerts_status_created
    ON sos_alerts (status, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_sos_alerts_emergency_id
    ON sos_alerts (emergency_id);

CREATE INDEX IF NOT EXISTS idx_users_username
    ON users (username);
