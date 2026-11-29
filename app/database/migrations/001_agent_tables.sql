-- Migration 001: risk review workflow tables (Phase 2).
--
-- NON-DESTRUCTIVE and idempotent: safe to run against a database that
-- already holds business data, and safe to run twice. It only creates what
-- is missing and never drops or alters an existing table.
--
-- Use this to add the Phase 2 tables to an existing database. Do NOT use
-- schema.sql for that - schema.sql drops and recreates every table.
--
-- Requires PostgreSQL 11+ (EXECUTE FUNCTION).
--
--   psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f app/database/migrations/001_agent_tables.sql
--
-- Keep in step with the "Agent workflow & audit domain" block in schema.sql;
-- tests/test_migrations.py fails if the two produce different columns,
-- constraints or indexes.

BEGIN;

CREATE TABLE IF NOT EXISTS agent_runs (
    id               SERIAL PRIMARY KEY,
    status           TEXT NOT NULL DEFAULT 'running'
                     CHECK (status IN ('running', 'completed', 'failed')),
    reasoning_status TEXT NOT NULL DEFAULT 'pending'
                     CHECK (reasoning_status IN ('pending', 'complete', 'partial', 'unavailable')),
    triggered_by     TEXT NOT NULL,
    started_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at      TIMESTAMPTZ,
    risk_count       INTEGER NOT NULL DEFAULT 0,
    analyzed_count   INTEGER NOT NULL DEFAULT 0,
    llm_calls        INTEGER NOT NULL DEFAULT 0,
    error_code       TEXT,
    findings         JSONB NOT NULL DEFAULT '[]'::jsonb
);

CREATE TABLE IF NOT EXISTS agent_actions (
    id            SERIAL PRIMARY KEY,
    run_id        INTEGER NOT NULL REFERENCES agent_runs(id),
    risk_key      TEXT NOT NULL,
    action_type   TEXT NOT NULL,
    dedupe_key    TEXT NOT NULL,
    title         TEXT NOT NULL,
    rationale     TEXT NOT NULL,
    params        JSONB NOT NULL,
    status        TEXT NOT NULL DEFAULT 'proposed'
                  CHECK (status IN ('proposed', 'approved', 'executed', 'failed', 'rejected')),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    decided_by    TEXT,
    decided_role  TEXT,
    decided_at    TIMESTAMPTZ,
    decision_note TEXT,
    executed_at   TIMESTAMPTZ,
    outcome       JSONB,
    error_message TEXT
);

CREATE INDEX IF NOT EXISTS idx_agent_actions_run ON agent_actions (run_id);

CREATE UNIQUE INDEX IF NOT EXISTS uq_agent_actions_open
    ON agent_actions (action_type, dedupe_key)
    WHERE status IN ('proposed', 'approved');

CREATE TABLE IF NOT EXISTS agent_audit_events (
    id          BIGSERIAL PRIMARY KEY,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    run_id      INTEGER REFERENCES agent_runs(id),
    action_id   INTEGER REFERENCES agent_actions(id),
    event_type  TEXT NOT NULL,
    actor       TEXT NOT NULL,
    actor_role  TEXT NOT NULL,
    detail      JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX IF NOT EXISTS idx_agent_audit_events_run ON agent_audit_events (run_id, id);
CREATE INDEX IF NOT EXISTS idx_agent_audit_events_action ON agent_audit_events (action_id, id);

CREATE OR REPLACE FUNCTION reject_audit_event_change() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'agent_audit_events is append-only';
END;
$$ LANGUAGE plpgsql;

-- Drop-then-create rather than CREATE OR REPLACE TRIGGER (PostgreSQL 14+),
-- so the migration also runs on 11-13. Inside the transaction there is no
-- moment where the table is unprotected.
DROP TRIGGER IF EXISTS agent_audit_events_append_only ON agent_audit_events;
CREATE TRIGGER agent_audit_events_append_only
    BEFORE UPDATE OR DELETE ON agent_audit_events
    FOR EACH ROW EXECUTE FUNCTION reject_audit_event_change();

COMMIT;
