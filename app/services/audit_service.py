"""Append-only audit trail for the agent workflow.

Every state change in a risk review - a run starting, an action being
proposed, approved, executed, rejected - writes one row to
agent_audit_events. The table rejects UPDATE and DELETE at the database
level (see the trigger in schema.sql), so this module only ever inserts.

Pass `cursor` to write the event inside the caller's transaction. That is
how a state change and its audit event commit together or not at all - an
approval can't be recorded without its event, or vice versa.

What goes in `detail`: identifiers, counts, statuses, short reasons.
Never credentials, never raw model output, never message bodies destined
for a third party - those live on the action row, where access is the
same as the action itself.
"""

import json

from app.database.db import get_connection

EVENT_TYPES = {
    "run_started",
    "risk_analyzed",
    "risk_analysis_failed",
    "action_proposed",
    "action_proposal_invalid",
    "action_proposal_duplicate",
    "run_completed",
    "run_failed",
    "run_notified",
    "run_notification_failed",
    "action_approved",
    "action_rejected",
    "action_executed",
    "action_execution_failed",
    "action_decision_conflict",
}

_MAX_LIST_LIMIT = 500


def record_event(
    event_type: str,
    *,
    actor: str,
    actor_role: str,
    run_id: int | None = None,
    action_id: int | None = None,
    detail: dict | None = None,
    cursor=None,
) -> int:
    """Insert one audit event and return its id."""
    if event_type not in EVENT_TYPES:
        # A typo here would silently create an event nobody queries for.
        raise ValueError(f"Unknown audit event type: {event_type}")

    params = (run_id, action_id, event_type, actor, actor_role, json.dumps(detail or {}, default=str))
    query = """
        INSERT INTO agent_audit_events (run_id, action_id, event_type, actor, actor_role, detail)
        VALUES (%s, %s, %s, %s, %s, %s::jsonb)
        RETURNING id
    """

    if cursor is not None:
        cursor.execute(query, params)
        return int(cursor.fetchone()[0])

    conn = get_connection()
    own_cursor = conn.cursor()
    try:
        own_cursor.execute(query, params)
        event_id = int(own_cursor.fetchone()[0])
        conn.commit()
    finally:
        own_cursor.close()
        conn.close()
    return event_id


def list_events(run_id: int | None = None, action_id: int | None = None, limit: int = 100) -> list[dict]:
    """Audit events, oldest first, optionally narrowed to a run or an action."""
    limit = max(1, min(int(limit), _MAX_LIST_LIMIT))
    conditions, params = [], []
    if run_id is not None:
        conditions.append("run_id = %s")
        params.append(run_id)
    if action_id is not None:
        conditions.append("action_id = %s")
        params.append(action_id)
    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    # The newest `limit` events, returned oldest-first so they read as a timeline.
    query = f"""
        SELECT id, occurred_at, run_id, action_id, event_type, actor, actor_role, detail
        FROM (
            SELECT * FROM agent_audit_events {where} ORDER BY id DESC LIMIT %s
        ) recent
        ORDER BY id
    """

    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(query, (*params, limit))
        rows = cursor.fetchall()
    finally:
        cursor.close()
        conn.close()

    return [
        {
            "id": int(row[0]),
            "occurred_at": row[1].isoformat(),
            "run_id": row[2],
            "action_id": row[3],
            "event_type": row[4],
            "actor": row[5],
            "actor_role": row[6],
            "detail": row[7] or {},
        }
        for row in rows
    ]
