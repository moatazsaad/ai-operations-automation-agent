"""One-time convenience script for fresh local setup.

Applies schema.sql (drops/recreates the nine app tables, including
the agent run history and audit log) and seed.sql
(synthetic demo data) against whatever DATABASE_URL points to.

This is destructive to those nine tables - only run it against a new,
empty, or disposable database, never against a database holding real
data you want to keep.

Usage:
    python -m app.database.init_db
"""

from pathlib import Path

from app.database.db import get_connection

SQL_DIR = Path(__file__).parent


def _run_sql_file(cursor, filename: str) -> None:
    sql = (SQL_DIR / filename).read_text(encoding="utf-8")
    cursor.execute(sql)


def main() -> None:
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            _run_sql_file(cursor, "schema.sql")
            _run_sql_file(cursor, "seed.sql")
        conn.commit()
        print("Applied schema.sql and seed.sql.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
