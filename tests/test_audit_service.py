"""Tests for app/services/audit_service.py and the append-only guarantee
on agent_audit_events (enforced by a trigger in schema.sql)."""

import psycopg2
import pytest

from app.database.db import get_connection
from app.services.audit_service import list_events, record_event

pytestmark = pytest.mark.usefixtures("clean_agent_tables")


def _run_id() -> int:
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("INSERT INTO agent_runs (triggered_by) VALUES ('tester') RETURNING id")
            run_id = cursor.fetchone()[0]
        conn.commit()
    finally:
        conn.close()
    return run_id


def test_recorded_events_are_listed_oldest_first():
    run_id = _run_id()
    record_event("run_started", actor="alice", actor_role="operator", run_id=run_id)
    record_event("run_completed", actor="alice", actor_role="operator", run_id=run_id, detail={"risk_count": 7})

    events = list_events(run_id=run_id)

    assert [e["event_type"] for e in events] == ["run_started", "run_completed"]
    assert events[1]["detail"] == {"risk_count": 7}
    assert events[0]["actor"] == "alice"
    assert events[0]["actor_role"] == "operator"


def test_unknown_event_type_is_rejected():
    with pytest.raises(ValueError):
        record_event("run_strated", actor="alice", actor_role="operator")


def test_list_is_filtered_by_run():
    first, second = _run_id(), _run_id()
    record_event("run_started", actor="a", actor_role="operator", run_id=first)
    record_event("run_started", actor="b", actor_role="operator", run_id=second)

    assert [e["actor"] for e in list_events(run_id=second)] == ["b"]


def test_limit_keeps_the_most_recent_events():
    run_id = _run_id()
    for actor in ("one", "two", "three"):
        record_event("run_started", actor=actor, actor_role="operator", run_id=run_id)

    assert [e["actor"] for e in list_events(run_id=run_id, limit=2)] == ["two", "three"]


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE agent_audit_events SET actor = 'mallory'",
        "DELETE FROM agent_audit_events",
    ],
)
def test_audit_events_cannot_be_changed_or_deleted(statement):
    record_event("run_started", actor="alice", actor_role="operator")

    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            with pytest.raises(psycopg2.Error, match="append-only"):
                cursor.execute(statement)
        conn.rollback()
    finally:
        conn.close()

    assert [e["actor"] for e in list_events()] == ["alice"]


def test_event_written_in_a_rolled_back_transaction_does_not_persist():
    """record_event(cursor=...) joins the caller's transaction, so a state
    change and its audit event succeed or fail together."""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            record_event("run_started", actor="alice", actor_role="operator", cursor=cursor)
        conn.rollback()
    finally:
        conn.close()

    assert list_events() == []
