"""app/database/migrations/001_agent_tables.sql against schema.sql.

The migration exists so the Phase 2 tables can be added to a database that
already holds data (schema.sql would drop everything). These tests check
that it is idempotent, that it doesn't touch existing rows, and that it
produces exactly the same agent tables as schema.sql - so the two can't
drift apart unnoticed.

Each test runs in its own throwaway PostgreSQL schema (namespace) inside
ai_ops_test, so nothing here touches the tables the other tests use.
"""

import shutil
import subprocess
import uuid

import psycopg2
import pytest

from tests.conftest import REPO_ROOT, _test_url

MIGRATION = (REPO_ROOT / "app" / "database" / "migrations" / "001_agent_tables.sql").read_text(encoding="utf-8")
AGENT_TABLES = ("agent_runs", "agent_actions", "agent_audit_events")


@pytest.fixture
def scratch_schema():
    """A fresh, empty schema first on the search_path; dropped afterwards."""
    name = f"mig_{uuid.uuid4().hex[:8]}"
    conn = psycopg2.connect(_test_url)
    conn.autocommit = True
    with conn.cursor() as cursor:
        cursor.execute(f'CREATE SCHEMA "{name}"')
        cursor.execute(f'SET search_path TO "{name}"')
    try:
        yield conn, name
    finally:
        with conn.cursor() as cursor:
            cursor.execute("SET search_path TO public")
            cursor.execute(f'DROP SCHEMA "{name}" CASCADE')
        conn.close()


def _shape(conn, schema: str) -> dict:
    """Columns, constraints and indexes of the agent tables in one schema,
    in a form that doesn't depend on the schema's name."""
    with conn.cursor() as cursor:
        cursor.execute(
            """
            SELECT table_name, column_name, data_type, is_nullable,
                   regexp_replace(coalesce(column_default, ''), '"?' || %s || '"?\\.', '', 'g')
            FROM information_schema.columns
            WHERE table_schema = %s AND table_name = ANY(%s)
            ORDER BY table_name, ordinal_position
            """,
            (schema, schema, list(AGENT_TABLES)),
        )
        columns = cursor.fetchall()
        cursor.execute(
            """
            SELECT cl.relname, pg_get_constraintdef(co.oid)
            FROM pg_constraint co
            JOIN pg_class cl ON cl.oid = co.conrelid
            JOIN pg_namespace ns ON ns.oid = cl.relnamespace
            WHERE ns.nspname = %s AND cl.relname = ANY(%s)
            ORDER BY 1, 2
            """,
            (schema, list(AGENT_TABLES)),
        )
        constraints = [(table, definition.replace(f'"{schema}".', "").replace(f"{schema}.", ""))
                       for table, definition in cursor.fetchall()]
        cursor.execute(
            """
            SELECT tablename, indexname, replace(indexdef, %s, '')
            FROM pg_indexes
            WHERE schemaname = %s AND tablename = ANY(%s)
            ORDER BY 1, 2
            """,
            (f"{schema}.", schema, list(AGENT_TABLES)),
        )
        indexes = cursor.fetchall()
        cursor.execute(
            """
            SELECT tg.tgname
            FROM pg_trigger tg
            JOIN pg_class cl ON cl.oid = tg.tgrelid
            JOIN pg_namespace ns ON ns.oid = cl.relnamespace
            WHERE ns.nspname = %s AND NOT tg.tgisinternal
            """,
            (schema,),
        )
        triggers = sorted(row[0] for row in cursor.fetchall())
    return {"columns": columns, "constraints": constraints, "indexes": indexes, "triggers": triggers}


def test_migration_matches_schema_sql(scratch_schema):
    conn, name = scratch_schema
    with conn.cursor() as cursor:
        cursor.execute(MIGRATION)

    migrated = _shape(conn, name)
    from_schema_sql = _shape(conn, "public")  # applied by conftest from schema.sql

    assert migrated["columns"] and migrated == from_schema_sql


def test_migration_is_idempotent(scratch_schema):
    conn, name = scratch_schema
    with conn.cursor() as cursor:
        cursor.execute(MIGRATION)
        cursor.execute(MIGRATION)

    assert _shape(conn, name)["triggers"] == ["agent_audit_events_append_only"]


def test_migration_keeps_existing_rows(scratch_schema):
    conn, _ = scratch_schema
    with conn.cursor() as cursor:
        cursor.execute(MIGRATION)
        cursor.execute("INSERT INTO agent_runs (triggered_by) VALUES ('before re-run') RETURNING id")
        run_id = cursor.fetchone()[0]
        cursor.execute("INSERT INTO agent_audit_events (run_id, event_type, actor, actor_role) VALUES (%s, 'run_started', 'a', 'operator')", (run_id,))
        cursor.execute(MIGRATION)
        cursor.execute("SELECT count(*) FROM agent_runs")
        runs = cursor.fetchone()[0]
        cursor.execute("SELECT count(*) FROM agent_audit_events")
        events = cursor.fetchone()[0]

    assert (runs, events) == (1, 1)


def test_migration_installs_the_append_only_trigger(scratch_schema):
    conn, _ = scratch_schema
    with conn.cursor() as cursor:
        cursor.execute(MIGRATION)
        cursor.execute("INSERT INTO agent_audit_events (event_type, actor, actor_role) VALUES ('run_started', 'a', 'operator')")
        with pytest.raises(psycopg2.Error, match="append-only"):
            cursor.execute("DELETE FROM agent_audit_events")


def test_migration_never_drops_anything():
    statements = [line.strip().upper() for line in MIGRATION.splitlines() if not line.strip().startswith("--")]
    risky = [s for s in statements if s.startswith(("DROP TABLE", "TRUNCATE", "DELETE", "ALTER TABLE"))]
    # The only DROP allowed is the trigger re-create.
    assert risky == []
    assert [s for s in statements if s.startswith("DROP")] == [
        "DROP TRIGGER IF EXISTS AGENT_AUDIT_EVENTS_APPEND_ONLY ON AGENT_AUDIT_EVENTS;"
    ]


@pytest.mark.skipif(shutil.which("git") is None or not (REPO_ROOT / ".git").exists(), reason="needs a git checkout")
def test_every_sql_file_under_app_database_is_committable():
    """.gitignore ignores *.sql so a database dump can't be committed by
    accident. That rule has twice silently swallowed a file the project needs
    (seed.sql in Phase 1, this migration in Phase 2). Fail loudly instead."""
    sql_files = sorted(str(p.relative_to(REPO_ROOT)) for p in (REPO_ROOT / "app" / "database").rglob("*.sql"))
    ignored = subprocess.run(
        ["git", "check-ignore", "--no-index", *sql_files], cwd=REPO_ROOT, capture_output=True, text=True,
    ).stdout.split()

    assert sql_files and ignored == []
