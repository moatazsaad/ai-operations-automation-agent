"""Build the ai_ops_eval database for one scenario.

Every scenario starts from app/database/schema.sql (which drops and
recreates all nine tables) and then loads its own synthetic data, so no
state carries over between scenarios. The `baseline` scenario is the
project's own app/database/seed.sql; the others live in
evals/datasets/scenarios/<name>.sql. Like seed.sql, scenario dates are
relative to CURRENT_DATE, so the ground truth holds on any day.
"""

from pathlib import Path

import psycopg2

from evals.environment import EVAL_DATABASE_URL, MAINTENANCE_URL

REPO_ROOT = Path(__file__).resolve().parent.parent
SCENARIO_DIR = Path(__file__).resolve().parent / "datasets" / "scenarios"
SCHEMA = REPO_ROOT / "app" / "database" / "schema.sql"


def scenario_path(name: str) -> Path:
    if name == "baseline":
        return REPO_ROOT / "app" / "database" / "seed.sql"
    if not name.replace("_", "").isalnum():
        raise ValueError(f"Bad scenario name: {name!r}")
    path = SCENARIO_DIR / f"{name}.sql"
    if not path.exists():
        raise FileNotFoundError(f"No scenario file {path}")
    return path


def ensure_database() -> None:
    try:
        psycopg2.connect(EVAL_DATABASE_URL).close()
        return
    except psycopg2.OperationalError:
        pass
    db_name = EVAL_DATABASE_URL.rsplit("/", 1)[-1].split("?", 1)[0]
    conn = psycopg2.connect(MAINTENANCE_URL)
    conn.autocommit = True
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT 1 FROM pg_database WHERE datname = %s", (db_name,))
            if cursor.fetchone() is None:
                cursor.execute(f'CREATE DATABASE "{db_name}"')
    finally:
        conn.close()


def load_scenario(name: str) -> None:
    ensure_database()
    conn = psycopg2.connect(EVAL_DATABASE_URL)
    try:
        with conn.cursor() as cursor:
            cursor.execute(SCHEMA.read_text(encoding="utf-8"))
            cursor.execute(scenario_path(name).read_text(encoding="utf-8"))
        conn.commit()
    finally:
        conn.close()


def clean_agent_tables() -> None:
    """Between repeats of a review, so dedupe against the previous
    repeat's open actions doesn't skip every proposal."""
    conn = psycopg2.connect(EVAL_DATABASE_URL)
    try:
        with conn.cursor() as cursor:
            cursor.execute("TRUNCATE agent_audit_events, agent_actions, agent_runs RESTART IDENTITY CASCADE")
        conn.commit()
    finally:
        conn.close()
