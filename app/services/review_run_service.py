"""Persistence for risk review runs (the agent_runs table).

A run row is written as 'running' *before* any model work starts, so a
process that dies mid-review leaves a visible stuck run instead of
silence. Every transition writes its audit event in the same transaction.
"""

import json

from app.database.db import get_connection
from app.services.audit_service import record_event

_RUN_COLUMNS = """id, status, reasoning_status, triggered_by, started_at, finished_at,
    risk_count, analyzed_count, llm_calls, error_code, findings"""


def _row_to_run(row, include_findings: bool = True) -> dict:
    run = {
        "id": row[0],
        "status": row[1],
        "reasoning_status": row[2],
        "triggered_by": row[3],
        "started_at": row[4].isoformat(),
        "finished_at": row[5].isoformat() if row[5] is not None else None,
        "risk_count": row[6],
        "analyzed_count": row[7],
        "llm_calls": row[8],
        "error_code": row[9],
    }
    if include_findings:
        run["findings"] = row[10] or []
    return run


def create_run(*, actor: str, actor_role: str) -> int:
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("INSERT INTO agent_runs (triggered_by) VALUES (%s) RETURNING id", (actor,))
            run_id = int(cursor.fetchone()[0])
            record_event("run_started", actor=actor, actor_role=actor_role, run_id=run_id, cursor=cursor)
        conn.commit()
    finally:
        conn.close()
    return run_id


def finish_run(
    run_id: int,
    *,
    actor: str,
    actor_role: str,
    status: str,
    reasoning_status: str,
    findings: list,
    risk_count: int,
    analyzed_count: int,
    llm_calls: int,
    proposed_action_ids: list[int],
    error_code: str | None = None,
) -> None:
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                UPDATE agent_runs
                SET status = %s, reasoning_status = %s, finished_at = now(), findings = %s::jsonb,
                    risk_count = %s, analyzed_count = %s, llm_calls = %s, error_code = %s
                WHERE id = %s
                """,
                (status, reasoning_status, json.dumps(findings, default=str), risk_count, analyzed_count,
                 llm_calls, error_code, run_id),
            )
            record_event(
                "run_completed" if status == "completed" else "run_failed",
                actor=actor,
                actor_role=actor_role,
                run_id=run_id,
                detail={
                    "reasoning_status": reasoning_status,
                    "risk_count": risk_count,
                    "analyzed_count": analyzed_count,
                    "llm_calls": llm_calls,
                    "proposed_action_ids": proposed_action_ids,
                    **({"error_code": error_code} if error_code else {}),
                },
                cursor=cursor,
            )
        conn.commit()
    finally:
        conn.close()


class RunNotFound(Exception):
    pass


def get_run(run_id: int) -> dict:
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(f"SELECT {_RUN_COLUMNS} FROM agent_runs WHERE id = %s", (run_id,))
            row = cursor.fetchone()
    finally:
        conn.close()
    if row is None:
        raise RunNotFound()
    return _row_to_run(row)


def list_runs(limit: int = 20) -> list[dict]:
    """Recent runs, newest first, without the (large) findings payload."""
    limit = max(1, min(int(limit), 100))
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(f"SELECT {_RUN_COLUMNS} FROM agent_runs ORDER BY id DESC LIMIT %s", (limit,))
            rows = cursor.fetchall()
    finally:
        conn.close()
    return [_row_to_run(row, include_findings=False) for row in rows]
