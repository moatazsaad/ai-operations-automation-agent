-- Schema for the AI Operations Automation Agent.
--
-- This defines every table the service layer in app/services/ queries.
-- It is written to be idempotent for a fresh/throwaway database (local
-- dev setup, CI, or a test database) - it drops and recreates these nine
-- tables every time it runs, which includes the agent run history and the
-- audit log. Do NOT run this against a database that already holds data
-- you want to keep.
--
-- All data in this project is synthetic. Two loaders fill it:
-- seed.sql (small fixture the tests assert on) and seed_synthetic.py
-- (the larger demo dataset, which also applies this file).
--
-- Apply with:
--   psql "$DATABASE_URL" -f app/database/schema.sql
--   psql "$DATABASE_URL" -f app/database/seed.sql   -- optional synthetic data

DROP TABLE IF EXISTS agent_audit_events CASCADE;
DROP TABLE IF EXISTS agent_actions CASCADE;
DROP TABLE IF EXISTS agent_runs CASCADE;
DROP TABLE IF EXISTS purchase_orders CASCADE;
DROP TABLE IF EXISTS inventory CASCADE;
DROP TABLE IF EXISTS suppliers CASCADE;
DROP TABLE IF EXISTS orders CASCADE;
DROP TABLE IF EXISTS products CASCADE;
DROP TABLE IF EXISTS customers CASCADE;

-- Sales / KPI domain -----------------------------------------------------

CREATE TABLE customers (
    id   SERIAL PRIMARY KEY,
    name TEXT NOT NULL
);

CREATE TABLE products (
    id       SERIAL PRIMARY KEY,
    name     TEXT NOT NULL,
    category TEXT             -- set by seed_synthetic.py
);

-- A customer buys a product from us. These sales rows feed the revenue metrics.
CREATE TABLE orders (
    id          SERIAL PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    product_id  INTEGER NOT NULL REFERENCES products(id),
    total_amount NUMERIC(12, 2) NOT NULL CHECK (total_amount >= 0),
    status      TEXT NOT NULL CHECK (status IN ('completed', 'pending', 'cancelled')),
    order_date  DATE NOT NULL
);

CREATE INDEX idx_orders_status_date ON orders (status, order_date);

-- Procurement / operations domain ----------------------------------------

CREATE TABLE suppliers (
    id   SERIAL PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);

-- Here we are the buyer. An empty actual delivery date means the PO is still open.
CREATE TABLE purchase_orders (
    id                     SERIAL PRIMARY KEY,
    supplier_id            INTEGER NOT NULL REFERENCES suppliers(id),
    item_name              TEXT NOT NULL,
    order_date             DATE,  -- set by seed_synthetic.py
    expected_delivery_date DATE NOT NULL,
    actual_delivery_date   DATE,
    status                 TEXT NOT NULL DEFAULT 'open',
    total_amount           NUMERIC(12, 2) NOT NULL CHECK (total_amount >= 0)
);

CREATE INDEX idx_purchase_orders_supplier ON purchase_orders (supplier_id);
CREATE INDEX idx_purchase_orders_delivery ON purchase_orders (actual_delivery_date, expected_delivery_date);

-- One row tells us how much we have and when to reorder that item.
CREATE TABLE inventory (
    id              SERIAL PRIMARY KEY,
    item_name       TEXT NOT NULL,
    category        TEXT NOT NULL,
    current_stock   INTEGER NOT NULL CHECK (current_stock >= 0),
    reorder_point   INTEGER NOT NULL CHECK (reorder_point >= 0),
    safety_stock    INTEGER NOT NULL CHECK (safety_stock >= 0)
);

-- Agent workflow & audit domain ----------------------------------------------
-- Written by the risk review workflow (app/workflows/risk_review.py) and
-- the action service. Nothing here is read by the dashboard metrics.

-- One row per risk review. `findings` is the deterministic risk register
-- as it stood when the run executed, plus the model's analysis of each
-- risk - a snapshot, so an old run still shows what it was based on even
-- after the underlying data changes.
-- One run is a saved review. Several proposed actions can belong to it.
CREATE TABLE agent_runs (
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

-- One row per proposed action. The status column is the approval state
-- machine: proposed -> approved -> executed | failed, or proposed -> rejected.
CREATE TABLE agent_actions (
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

CREATE INDEX idx_agent_actions_run ON agent_actions (run_id);

-- At most one open action per (action type, target). The target
-- (dedupe_key) is the supplier for escalations and supplier flags, the
-- item for requisitions and alternative-supplier recommendations, and the
-- risk for notifications - so a second review, or a second risk that
-- implicates the same supplier, can't queue the same thing twice for
-- someone to approve twice.
CREATE UNIQUE INDEX uq_agent_actions_open
    ON agent_actions (action_type, dedupe_key)
    WHERE status IN ('proposed', 'approved');

-- Append-only audit trail. The trigger below rejects UPDATE and DELETE
-- for every role, including the app's. It does not stop TRUNCATE or
-- DROP, and the table owner can remove the trigger - it guards against
-- application bugs and casual edits, not against a database superuser.
-- Each event adds a step to the history, so we can see who decided what.
CREATE TABLE agent_audit_events (
    id          BIGSERIAL PRIMARY KEY,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    run_id      INTEGER REFERENCES agent_runs(id),
    action_id   INTEGER REFERENCES agent_actions(id),
    event_type  TEXT NOT NULL,
    actor       TEXT NOT NULL,
    actor_role  TEXT NOT NULL,
    detail      JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX idx_agent_audit_events_run ON agent_audit_events (run_id, id);
CREATE INDEX idx_agent_audit_events_action ON agent_audit_events (action_id, id);

CREATE OR REPLACE FUNCTION reject_audit_event_change() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'agent_audit_events is append-only';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER agent_audit_events_append_only
    BEFORE UPDATE OR DELETE ON agent_audit_events
    FOR EACH ROW EXECUTE FUNCTION reject_audit_event_change();
