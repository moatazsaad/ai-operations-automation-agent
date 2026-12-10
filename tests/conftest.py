"""Test session setup.

Points the app at a dedicated 'ai_ops_test' database (derived from the
same credentials in DATABASE_URL, never the dev database itself),
creates it if needed, and loads app/database/schema.sql + seed.sql into
it. This all happens at import time, before any test module imports
app.database.db - that module reads DATABASE_URL once, at import time,
so the override has to land first.
"""

import os
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import psycopg2
import pytest
from dotenv import load_dotenv

load_dotenv()

TEST_DB_NAME = "ai_ops_test"
REPO_ROOT = Path(__file__).resolve().parent.parent


def _with_db_name(url: str, db_name: str) -> str:
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, f"/{db_name}", parts.query, parts.fragment))


_base_url = os.environ.get("DATABASE_URL")
if not _base_url:
    raise RuntimeError(
        "DATABASE_URL is not set. Tests reuse your local Postgres credentials "
        "but run against a separate 'ai_ops_test' database - set DATABASE_URL "
        "(e.g. in .env) before running the suite."
    )

_test_url = os.environ.get("TEST_DATABASE_URL") or _with_db_name(_base_url, TEST_DB_NAME)
_maintenance_url = _with_db_name(_test_url, "postgres")

# Everything app.* imports after this point sees the test database.
os.environ["DATABASE_URL"] = _test_url

# Fixed, throwaway values for the credentials the app reads at import
# time. These deliberately *overwrite* anything load_dotenv() pulled in
# from a local .env, so the suite asserts against known test values and
# never exercises (or risks logging) a real secret.
os.environ["APP_API_KEY"] = "test-api-key"
os.environ["SLACK_SIGNING_SECRET"] = "test-signing-secret"
os.environ["SLACK_BOT_TOKEN"] = "xoxb-test-not-a-real-token"
os.environ["ALLOWED_ORIGINS"] = "http://localhost:3000"
# Off unless a test turns it on with monkeypatch, so no test can ever try to
# post a risk review notification to a channel named in a local .env.
os.environ["SLACK_OPS_CHANNEL"] = ""
os.environ["JWT_SECRET"] = "test-jwt-secret-not-used-anywhere-real"
# The public guest session is off unless a test turns it on.
os.environ["PUBLIC_DEMO"] = "false"

# TestClient speaks plain HTTP, so Secure cookies would never be sent back.
os.environ["COOKIE_SECURE"] = "false"

# Test accounts. Hashes are generated from the throwaway passwords below
# with a low iteration count so the suite stays fast - real deployments
# use the default work factor in app.security.hash_password.
OPERATOR_USERNAME = "test-operator"
OPERATOR_PASSWORD = "operator-password"
DEMO_USERNAME = "test-demo"
DEMO_PASSWORD = "demo-password"

# app.security reads this configuration from the environment at call
# time, not at import time, so import order doesn't matter here.
from app import security as _security  # noqa: E402

os.environ["AUTH_USERNAME"] = OPERATOR_USERNAME
os.environ["AUTH_PASSWORD_HASH"] = _security.hash_password(OPERATOR_PASSWORD, iterations=1_000)
os.environ["DEMO_USERNAME"] = DEMO_USERNAME
os.environ["DEMO_PASSWORD_HASH"] = _security.hash_password(DEMO_PASSWORD, iterations=1_000)


@pytest.fixture(autouse=True)
def reset_rate_limiter():
    """Rate-limit counters live in process memory and are keyed by client
    IP, which is the same "testclient" address for every test. Without
    this reset, logins and requests from earlier tests eat the budget and
    later tests get spurious 429s.
    """
    _security.limiter.reset()
    yield
    _security.limiter.reset()


@pytest.fixture
def clean_agent_tables():
    """Empty the agent workflow tables before and after a test.

    The business tables are read-only to every test, so they are seeded
    once per session. The agent tables are written to, so tests that touch
    them request this fixture. TRUNCATE (not DELETE) because the audit
    table's append-only trigger rejects row deletes - TRUNCATE is a
    table-level operation the row trigger doesn't see.
    """

    def _truncate():
        conn = psycopg2.connect(_test_url)
        try:
            with conn.cursor() as cursor:
                cursor.execute(
                    "TRUNCATE agent_audit_events, agent_actions, agent_runs RESTART IDENTITY CASCADE"
                )
            conn.commit()
        finally:
            conn.close()

    _truncate()
    yield
    _truncate()


def _ensure_test_database_exists() -> None:
    try:
        psycopg2.connect(_test_url).close()
        return
    except psycopg2.OperationalError:
        pass

    conn = psycopg2.connect(_maintenance_url)
    conn.autocommit = True
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT 1 FROM pg_database WHERE datname = %s", (TEST_DB_NAME,))
            if cursor.fetchone() is None:
                cursor.execute(f'CREATE DATABASE "{TEST_DB_NAME}"')
    finally:
        conn.close()


def _apply_schema_and_seed() -> None:
    sql_dir = REPO_ROOT / "app" / "database"
    conn = psycopg2.connect(_test_url)
    try:
        with conn.cursor() as cursor:
            cursor.execute((sql_dir / "schema.sql").read_text(encoding="utf-8"))
            cursor.execute((sql_dir / "seed.sql").read_text(encoding="utf-8"))
        conn.commit()
    finally:
        conn.close()



@pytest.fixture(scope="module")
def restore_fixture_data():
    """For a module that loads seed_synthetic.py's larger dataset.

    That loader rebuilds the test database with 20 suppliers and 300 POs;
    every other module asserts on seed.sql's small fixture. Re-apply
    schema.sql + seed.sql when the module finishes.
    """
    yield
    _apply_schema_and_seed()


_ensure_test_database_exists()
_apply_schema_and_seed()
