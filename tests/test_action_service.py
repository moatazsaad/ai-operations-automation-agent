"""Tests for app/services/action_service.py: the closed action catalog,
proposal validation, and the one-approval-one-execution guarantee.

Risks and snapshots come from the real seed data (see test_risk_service.py
for how each risk is derived). PO ids are seed insertion order:
#1/#2 Acme Steel Brackets (delayed), #3 Acme Circuit Boards (delivered),
#8 Falcon Conveyor Belts (delayed), #9 Nimbus LED Modules (delayed).
"""

import copy
import json
import threading
from datetime import timedelta

import pytest

from app.database.db import get_connection
from app.services import action_service
from app.services.action_service import (
    ACTION_CATALOG,
    ActionConflict,
    ActionNotFound,
    ProposalRejected,
    ProposedAction,
    approve_action,
    get_action,
    propose_action,
    reject_action,
    validate_proposal,
)
from app.services.audit_service import list_events
from app.services.risk_service import build_risk_register, load_snapshot

OPS_CHANNEL = "C-OPS-TEST"

# One valid proposal per catalog type: (risk_key, params).
VALID_PROPOSALS = {
    "escalate_supplier_delay": (
        "inventory_delayed_inbound:Conveyor Belts",
        {"supplier_name": "Falcon Logistics", "purchase_order_ids": [8], "request": "confirm_new_date"},
    ),
    "raise_reorder_requisition": (
        "inventory_no_inbound:Hydraulic Hoses",
        {"item_name": "Hydraulic Hoses", "quantity": 9, "justification": "Zero on hand."},
    ),
    "recommend_alternative_supplier": (
        "inventory_delayed_inbound:Steel Brackets",
        {"item_name": "Steel Brackets", "current_supplier_name": "Acme Robotics",
         "alternative_supplier_name": "Summit Materials"},
    ),
    "flag_supplier_for_review": (
        "supplier_unreliable:Acme Robotics",
        {"supplier_name": "Acme Robotics", "reason": "50% on-time on 20% of spend."},
    ),
    "notify_operations_channel": (
        "inventory_delayed_inbound:Conveyor Belts",
        {},
    ),
}


@pytest.fixture(scope="module")
def risks():
    return {risk["risk_key"]: risk for risk in build_risk_register()}


@pytest.fixture(scope="module")
def snapshot():
    return load_snapshot()


@pytest.fixture
def ops_channel(monkeypatch):
    monkeypatch.setenv("SLACK_OPS_CHANNEL", OPS_CHANNEL)


@pytest.fixture
def actions_dir(tmp_path, monkeypatch):
    path = tmp_path / "actions"
    monkeypatch.setattr(action_service, "ACTIONS_DIR", path)
    return path


@pytest.fixture
def run_id(clean_agent_tables):
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("INSERT INTO agent_runs (triggered_by) VALUES ('tester') RETURNING id")
            new_id = cursor.fetchone()[0]
        conn.commit()
    finally:
        conn.close()
    return new_id


class RecordingNotifier:
    def __init__(self):
        self.calls = []
        self.lock = threading.Lock()

    def __call__(self, channel, text):
        with self.lock:
            self.calls.append((channel, text))


def _proposal(action_type, params=None, rationale="Because the data says so."):
    return ProposedAction(
        action_type=action_type,
        params=params if params is not None else copy.deepcopy(VALID_PROPOSALS[action_type][1]),
        rationale=rationale,
    )


def _propose(run_id, risks, snapshot, action_type, params=None):
    risk_key = VALID_PROPOSALS[action_type][0]
    return propose_action(
        run_id=run_id, risk=risks[risk_key], proposal=_proposal(action_type, params),
        snapshot=snapshot, actor="operator-1", actor_role="operator",
    )


def _event_types(**filters):
    return [event["event_type"] for event in list_events(**filters)]


# --- Catalog -------------------------------------------------------------------


def test_every_catalog_type_has_a_valid_test_case():
    """Drift guard: adding an action type without tests fails here."""
    assert set(VALID_PROPOSALS) == set(ACTION_CATALOG)


@pytest.mark.usefixtures("ops_channel")
@pytest.mark.parametrize("action_type", sorted(VALID_PROPOSALS))
def test_valid_proposal_for_each_type(action_type, risks, snapshot):
    risk_key, _ = VALID_PROPOSALS[action_type]
    validated = validate_proposal(risks[risk_key], _proposal(action_type), snapshot)

    assert validated.action_type == action_type
    assert validated.corrections == []
    assert validated.title


def test_unknown_action_type_is_rejected(risks, snapshot):
    proposal = ProposedAction(action_type="delete_supplier", params={}, rationale="x")
    with pytest.raises(ProposalRejected, match="Unknown action type"):
        validate_proposal(risks["supplier_unreliable:Acme Robotics"], proposal, snapshot)


def test_action_type_must_apply_to_the_risk_type(risks, snapshot):
    # Alternative sourcing only makes sense for an item with late inbound supply.
    proposal = _proposal("recommend_alternative_supplier")
    with pytest.raises(ProposalRejected, match="does not apply"):
        validate_proposal(risks["supplier_unreliable:Acme Robotics"], proposal, snapshot)


def test_unknown_parameter_is_rejected(risks, snapshot):
    params = dict(VALID_PROPOSALS["flag_supplier_for_review"][1], execute_sql="DROP TABLE suppliers")
    with pytest.raises(ProposalRejected, match="Invalid parameters: execute_sql"):
        validate_proposal(risks["supplier_unreliable:Acme Robotics"], _proposal("flag_supplier_for_review", params), snapshot)


def test_oversized_text_is_rejected(risks, snapshot):
    params = dict(VALID_PROPOSALS["flag_supplier_for_review"][1], reason="x" * 5000)
    with pytest.raises(ProposalRejected, match="reason"):
        validate_proposal(risks["supplier_unreliable:Acme Robotics"], _proposal("flag_supplier_for_review", params), snapshot)


# --- Escalation validation -----------------------------------------------------


@pytest.mark.parametrize(
    "supplier, po_ids, reason",
    [
        ("Summit Materials", [8], "not implicated"),                       # not this risk's supplier
        ("Falcon Logistics'; DROP TABLE suppliers;--", [8], "not implicated"),
        ("Falcon Logistics", [3], "not currently delayed"),                 # #3 was delivered
        ("Falcon Logistics", [1], "different supplier"),                   # #1 is Acme's
        ("Falcon Logistics", [999], "not currently delayed"),
    ],
)
def test_escalation_entities_must_match_the_risk_and_current_data(risks, snapshot, supplier, po_ids, reason):
    params = dict(VALID_PROPOSALS["escalate_supplier_delay"][1], supplier_name=supplier, purchase_order_ids=po_ids)
    with pytest.raises(ProposalRejected, match=reason):
        validate_proposal(risks["inventory_delayed_inbound:Conveyor Belts"], _proposal("escalate_supplier_delay", params), snapshot)


def test_escalation_po_must_belong_to_this_risk(risks, snapshot):
    narrower = dict(risks["inventory_delayed_inbound:Steel Brackets"], purchase_order_ids=[1])
    params = {"supplier_name": "Acme Robotics", "purchase_order_ids": [1, 2], "request": "explain_delay"}
    with pytest.raises(ProposalRejected, match="not part of this risk"):
        validate_proposal(narrower, _proposal("escalate_supplier_delay", params), snapshot)


# --- Escalation text, written by code (Phase 3 stage 6) -----------------------
# seed.sql: PO #8 is Falcon's Conveyor Belts, expected CURRENT_DATE - 25;
# POs #1/#2 are Acme's Steel Brackets, expected CURRENT_DATE - 10 and - 5.


def _db_today():
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT CURRENT_DATE")
            return cursor.fetchone()[0]
    finally:
        conn.close()


def test_escalation_text_is_written_from_the_data(risks, snapshot):
    validated = validate_proposal(risks["inventory_delayed_inbound:Conveyor Belts"],
                                  _proposal("escalate_supplier_delay"), snapshot)
    today = _db_today()
    expected = (today - timedelta(days=25)).isoformat()

    assert validated.params["subject"] == ("Purchase order #8 past expected delivery date - "
                                           "please confirm a new delivery date")
    assert validated.params["body"] == (
        f"Hello Falcon Logistics,\n\n"
        f"As of {today.isoformat()}, our records show the following purchase order as not yet delivered:\n\n"
        f"- PO #8: Conveyor Belts, expected {expected}, 25 days past the expected date\n\n"
        f"Could you please confirm a new delivery date for this order?\n\nThank you."
    )


def test_escalation_lists_every_po_and_the_chosen_request(risks, snapshot):
    params = dict(ACME_ESCALATION, request="expedite")
    validated = validate_proposal(risks["inventory_delayed_inbound:Steel Brackets"],
                                  _proposal("escalate_supplier_delay", params), snapshot)
    body = validated.params["body"]

    assert validated.params["subject"].startswith("Purchase orders #1, #2 past expected delivery date")
    assert "- PO #1: Steel Brackets" in body and "10 days past" in body
    assert "- PO #2: Steel Brackets" in body and "5 days past" in body
    assert "whether these orders can be expedited" in body


@pytest.mark.parametrize("request_value", [None, "threaten_penalties", "Confirm a new date"])
def test_escalation_request_must_be_from_the_fixed_list(risks, snapshot, request_value):
    params = dict(VALID_PROPOSALS["escalate_supplier_delay"][1])
    if request_value is None:
        del params["request"]
    else:
        params["request"] = request_value
    with pytest.raises(ProposalRejected, match="Invalid parameters: request"):
        validate_proposal(risks["inventory_delayed_inbound:Conveyor Belts"],
                          _proposal("escalate_supplier_delay", params), snapshot)


def test_model_written_subject_and_body_are_replaced(risks, snapshot):
    # What the stage 5 baseline's drafts looked like: a pattern from one
    # late PO, and an impact the data doesn't show.
    params = dict(VALID_PROPOSALS["escalate_supplier_delay"][1], subject="Urgent",
                  body="Your consistent delays are impacting production schedules.")
    validated = validate_proposal(risks["inventory_delayed_inbound:Conveyor Belts"],
                                  _proposal("escalate_supplier_delay", params), snapshot)

    assert "production" not in validated.params["body"] and validated.params["subject"] != "Urgent"
    assert validated.corrections == ["model-written body, subject replaced by text written from the data"]


def test_every_derived_param_is_written_by_the_validator(risks, snapshot):
    for name, spec in ACTION_CATALOG.items():
        assert not spec.derived & set(spec.params_model.model_fields), name
    validated = validate_proposal(risks["inventory_delayed_inbound:Conveyor Belts"],
                                  _proposal("escalate_supplier_delay"), snapshot)
    assert ACTION_CATALOG["escalate_supplier_delay"].derived <= set(validated.params)


# --- Requisition validation ----------------------------------------------------


def test_requisition_quantity_is_computed_by_code(risks, snapshot):
    params = {"item_name": "Hydraulic Hoses", "quantity": 500, "justification": "Order lots."}
    validated = validate_proposal(risks["inventory_no_inbound:Hydraulic Hoses"], _proposal("raise_reorder_requisition", params), snapshot)

    assert validated.params["quantity"] == 9  # 6 + 3 - 0
    assert validated.corrections == ["quantity 500 replaced by computed recommendation 9"]


def test_requisition_may_suggest_a_qualified_supplier(risks, snapshot):
    params = {"item_name": "Packaging Film", "quantity": 8, "justification": "j", "suggested_supplier": "Blue Ridge Supplies"}
    validated = validate_proposal(risks["inventory_no_inbound:Packaging Film"], _proposal("raise_reorder_requisition", params), snapshot)

    assert validated.params["suggested_supplier"] == "Blue Ridge Supplies"


def test_requisition_rejects_an_unqualified_supplier(risks, snapshot):
    # Nobody has ever delivered Hydraulic Hoses, so nobody qualifies.
    params = {"item_name": "Hydraulic Hoses", "quantity": 9, "justification": "j", "suggested_supplier": "Summit Materials"}
    with pytest.raises(ProposalRejected, match="not qualified"):
        validate_proposal(risks["inventory_no_inbound:Hydraulic Hoses"], _proposal("raise_reorder_requisition", params), snapshot)


def test_requisition_item_must_match_the_risk(risks, snapshot):
    params = {"item_name": "Packaging Film", "quantity": 8, "justification": "j"}
    with pytest.raises(ProposalRejected, match="does not match"):
        validate_proposal(risks["inventory_no_inbound:Hydraulic Hoses"], _proposal("raise_reorder_requisition", params), snapshot)


# --- Alternative supplier validation -------------------------------------------


@pytest.mark.parametrize(
    "current, alternative, reason",
    [
        ("Acme Robotics", "Blue Ridge Supplies", "not qualified"),    # never delivered Steel Brackets
        ("Acme Robotics", "Acme Robotics", "same as the current"),
        ("Summit Materials", "Acme Robotics", "no delayed purchase order"),
        ("Acme Robotics", "Nobody Inc", "not qualified"),
    ],
)
def test_alternative_supplier_must_be_qualified_and_different(risks, snapshot, current, alternative, reason):
    params = {"item_name": "Steel Brackets", "current_supplier_name": current, "alternative_supplier_name": alternative}
    with pytest.raises(ProposalRejected, match=reason):
        validate_proposal(risks["inventory_delayed_inbound:Steel Brackets"], _proposal("recommend_alternative_supplier", params), snapshot)


def test_sole_source_item_has_no_acceptable_alternative(risks, snapshot):
    for alternative in ("Summit Materials", "Blue Ridge Supplies", "Orion Parts"):
        params = {"item_name": "Conveyor Belts", "current_supplier_name": "Falcon Logistics",
                  "alternative_supplier_name": alternative}
        with pytest.raises(ProposalRejected, match="not qualified"):
            validate_proposal(risks["inventory_delayed_inbound:Conveyor Belts"],
                              _proposal("recommend_alternative_supplier", params), snapshot)


def test_notification_needs_a_configured_channel(risks, snapshot, monkeypatch):
    monkeypatch.delenv("SLACK_OPS_CHANNEL", raising=False)
    with pytest.raises(ProposalRejected, match="SLACK_OPS_CHANNEL"):
        validate_proposal(risks["inventory_delayed_inbound:Conveyor Belts"], _proposal("notify_operations_channel"), snapshot)


# --- Proposal persistence ----------------------------------------------------------


def test_valid_proposal_is_stored_and_audited(run_id, risks, snapshot):
    action = _propose(run_id, risks, snapshot, "escalate_supplier_delay")

    assert action["status"] == "proposed"
    assert action["title"] == "Escalate delay to Falcon Logistics (PO #8)"
    assert _event_types(action_id=action["id"]) == ["action_proposed"]


def test_invalid_proposal_is_not_stored_but_is_audited(run_id, risks, snapshot):
    params = dict(VALID_PROPOSALS["escalate_supplier_delay"][1], purchase_order_ids=[1])

    assert _propose(run_id, risks, snapshot, "escalate_supplier_delay", params) is None
    (event,) = list_events(run_id=run_id)
    assert event["event_type"] == "action_proposal_invalid"
    assert "different supplier" in event["detail"]["reason"]


def test_duplicate_open_proposal_is_skipped(run_id, risks, snapshot):
    first = _propose(run_id, risks, snapshot, "flag_supplier_for_review")
    second = _propose(run_id, risks, snapshot, "flag_supplier_for_review")

    assert first is not None and second is None
    assert _event_types(run_id=run_id) == ["action_proposed", "action_proposal_duplicate"]


def _propose_for(run_id, risks, snapshot, risk_key, action_type, params):
    return propose_action(
        run_id=run_id, risk=risks[risk_key], proposal=_proposal(action_type, params),
        snapshot=snapshot, actor="operator-1", actor_role="operator",
    )


# Acme Robotics is implicated by two risks: its own reliability risk and
# the Steel Brackets delay (POs #1/#2). The live validation saw both risks
# propose the same escalation and the same flag in one review.
ACME_ESCALATION = {"supplier_name": "Acme Robotics", "purchase_order_ids": [1, 2], "request": "confirm_new_date"}


@pytest.mark.parametrize("action_type, params", [
    ("escalate_supplier_delay", ACME_ESCALATION),
    ("flag_supplier_for_review", {"supplier_name": "Acme Robotics", "reason": "Late on POs #1 and #2."}),
])
def test_same_supplier_through_a_second_risk_is_a_duplicate(run_id, risks, snapshot, action_type, params):
    first = _propose_for(run_id, risks, snapshot, "supplier_unreliable:Acme Robotics", action_type, params)
    second = _propose_for(run_id, risks, snapshot, "inventory_delayed_inbound:Steel Brackets", action_type, params)

    assert first is not None and second is None
    duplicate = list_events(run_id=run_id)[-1]
    assert duplicate["event_type"] == "action_proposal_duplicate"
    assert duplicate["detail"]["dedupe_key"] == "supplier_name=Acme Robotics"


def test_different_targets_of_one_type_are_not_duplicates(run_id, risks, snapshot):
    acme = _propose_for(run_id, risks, snapshot, "supplier_unreliable:Acme Robotics", "escalate_supplier_delay",
                        ACME_ESCALATION)
    falcon = _propose(run_id, risks, snapshot, "escalate_supplier_delay")

    assert acme is not None and falcon is not None


def test_notifications_are_deduplicated_per_risk(run_id, risks, snapshot, ops_channel):
    message = {}
    conveyor = _propose_for(run_id, risks, snapshot, "inventory_delayed_inbound:Conveyor Belts",
                            "notify_operations_channel", message)
    hoses = _propose_for(run_id, risks, snapshot, "inventory_no_inbound:Hydraulic Hoses",
                         "notify_operations_channel", message)
    again = _propose_for(run_id, risks, snapshot, "inventory_delayed_inbound:Conveyor Belts",
                         "notify_operations_channel", message)

    assert conveyor is not None and hoses is not None and again is None


def test_every_catalog_type_names_a_real_dedupe_param():
    for name, spec in ACTION_CATALOG.items():
        assert spec.dedupe_on is None or spec.dedupe_on in spec.params_model.model_fields, name


def test_closed_action_does_not_block_a_new_proposal(run_id, risks, snapshot):
    first = _propose(run_id, risks, snapshot, "flag_supplier_for_review")
    reject_action(first["id"], actor="operator-1", actor_role="operator")

    assert _propose(run_id, risks, snapshot, "flag_supplier_for_review") is not None


# --- Approval and execution --------------------------------------------------------


def test_approval_executes_and_records_the_full_chain(run_id, risks, snapshot, actions_dir):
    action = _propose(run_id, risks, snapshot, "escalate_supplier_delay")

    result = approve_action(action["id"], actor="operator-1", actor_role="operator", note="go")

    assert result["status"] == "executed"
    assert result["decided_by"] == "operator-1"
    assert result["decision_note"] == "go"
    assert result["outcome"]["sent"] is False
    document = (actions_dir / f"action_{action['id']}_escalate_supplier_delay.md").read_text()
    assert action["params"]["body"] in document
    assert "PO #8: Conveyor Belts" in document
    assert _event_types(action_id=action["id"]) == ["action_proposed", "action_approved", "action_executed"]


def test_second_approval_does_not_execute_or_notify_again(run_id, risks, snapshot, ops_channel):
    notifier = RecordingNotifier()
    action = _propose(run_id, risks, snapshot, "notify_operations_channel")

    approve_action(action["id"], actor="operator-1", actor_role="operator", notifier=notifier)
    with pytest.raises(ActionConflict) as conflict:
        approve_action(action["id"], actor="operator-1", actor_role="operator", notifier=notifier)

    assert conflict.value.current_status == "executed"
    assert len(notifier.calls) == 1
    assert _event_types(action_id=action["id"]) == [
        "action_proposed", "action_approved", "action_executed", "action_decision_conflict",
    ]


def test_concurrent_approvals_execute_exactly_once(run_id, risks, snapshot, ops_channel):
    notifier = RecordingNotifier()
    action = _propose(run_id, risks, snapshot, "notify_operations_channel")
    barrier = threading.Barrier(4)
    results = []

    def approve():
        barrier.wait()
        try:
            results.append(approve_action(action["id"], actor="operator-1", actor_role="operator", notifier=notifier)["status"])
        except ActionConflict:
            results.append("conflict")

    threads = [threading.Thread(target=approve) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert sorted(results) == ["conflict", "conflict", "conflict", "executed"]
    assert len(notifier.calls) == 1


def test_rejected_action_cannot_be_approved(run_id, risks, snapshot):
    action = _propose(run_id, risks, snapshot, "flag_supplier_for_review")
    rejected = reject_action(action["id"], actor="operator-1", actor_role="operator", note="Known issue")

    assert rejected["status"] == "rejected"
    assert rejected["decision_note"] == "Known issue"
    with pytest.raises(ActionConflict):
        approve_action(action["id"], actor="operator-1", actor_role="operator")
    assert get_action(action["id"])["status"] == "rejected"


def test_executed_action_cannot_be_rejected(run_id, risks, snapshot):
    action = _propose(run_id, risks, snapshot, "flag_supplier_for_review")
    approve_action(action["id"], actor="operator-1", actor_role="operator")

    with pytest.raises(ActionConflict):
        reject_action(action["id"], actor="operator-1", actor_role="operator")


def test_unknown_action_is_not_found(clean_agent_tables):
    with pytest.raises(ActionNotFound):
        approve_action(12345, actor="operator-1", actor_role="operator")


def test_stale_action_fails_instead_of_executing(run_id, risks, snapshot, actions_dir):
    action = _propose(run_id, risks, snapshot, "escalate_supplier_delay")

    def po_8_has_arrived():
        changed = copy.deepcopy(snapshot)
        changed["open_purchase_orders"] = [po for po in changed["open_purchase_orders"] if po["purchase_order_id"] != 8]
        return changed

    result = approve_action(action["id"], actor="operator-1", actor_role="operator", snapshot_loader=po_8_has_arrived)

    assert result["status"] == "failed"
    assert result["error_message"].startswith("Stale:")
    assert not actions_dir.exists()


def test_the_approved_escalation_text_is_what_executes(run_id, risks, snapshot, actions_dir):
    action = _propose(run_id, risks, snapshot, "escalate_supplier_delay")

    def a_day_later():
        # PO #8 is still late, one more day. Re-validation passes; the
        # approved text, with its own "as of" date, is what gets written.
        changed = copy.deepcopy(snapshot)
        for po in changed["open_purchase_orders"]:
            if po["purchase_order_id"] == 8:
                po["days_late"] += 1
        return changed

    result = approve_action(action["id"], actor="operator-1", actor_role="operator", snapshot_loader=a_day_later)

    assert result["status"] == "executed"
    document = (actions_dir / f"action_{action['id']}_escalate_supplier_delay.md").read_text()
    # The risk line is re-derived from current data (26 days); the
    # approved body keeps the 25 it was approved with.
    assert action["params"]["body"] in document
    assert "25 days past the expected date" in document and "26 days past" not in document


def test_escalation_stored_before_stage_6_fails_closed(run_id, risks, snapshot, actions_dir):
    # Pending escalations from before this change have a model-written
    # subject and body and no request. They must not execute.
    action = _propose(run_id, risks, snapshot, "escalate_supplier_delay")
    legacy = {"supplier_name": "Falcon Logistics", "purchase_order_ids": [8],
              "subject": "PO #8 overdue", "body": "Please confirm a delivery date."}
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("UPDATE agent_actions SET params = %s::jsonb WHERE id = %s", (json.dumps(legacy), action["id"]))
        conn.commit()
    finally:
        conn.close()

    result = approve_action(action["id"], actor="operator-1", actor_role="operator")

    assert result["status"] == "failed"
    assert result["error_message"] == "Stale: Invalid parameters: request"
    assert not actions_dir.exists()


def test_requisition_quantity_is_recomputed_at_execution(run_id, risks, snapshot, actions_dir):
    action = _propose(run_id, risks, snapshot, "raise_reorder_requisition")

    def two_hoses_arrived():
        changed = copy.deepcopy(snapshot)
        for item in changed["inventory"]:
            if item["item_name"] == "Hydraulic Hoses":
                item["current_stock"] = 2
        return changed

    result = approve_action(action["id"], actor="operator-1", actor_role="operator", snapshot_loader=two_hoses_arrived)

    assert result["status"] == "executed"
    assert result["outcome"]["corrections_at_execution"] == ["quantity 9 replaced by computed recommendation 7"]
    assert "Quantity: 7" in (actions_dir / f"action_{action['id']}_raise_reorder_requisition.md").read_text()


def test_alternative_supplier_execution_changes_no_purchase_orders(run_id, risks, snapshot, actions_dir):
    action = _propose(run_id, risks, snapshot, "recommend_alternative_supplier")

    result = approve_action(action["id"], actor="operator-1", actor_role="operator")

    assert result["status"] == "executed"
    assert result["outcome"]["purchase_orders_changed"] is False
    assert load_snapshot()["open_purchase_orders"] == snapshot["open_purchase_orders"]


def test_notification_accepts_no_model_written_text(risks, snapshot, ops_channel):
    """Live runs had the model announce actions that were still awaiting
    approval, so the message is no longer a parameter at all."""
    proposal = _proposal("notify_operations_channel", {"message": "Requisition raised and supplier escalated."})

    with pytest.raises(ProposalRejected, match="Invalid parameters: message"):
        validate_proposal(risks["inventory_delayed_inbound:Conveyor Belts"], proposal, snapshot)


def test_notification_is_built_from_the_current_risk(run_id, risks, snapshot, ops_channel):
    notifier = RecordingNotifier()
    action = _propose(run_id, risks, snapshot, "notify_operations_channel")

    approve_action(action["id"], actor="operator-1", actor_role="operator", notifier=notifier)

    ((channel, text),) = notifier.calls
    belts = risks["inventory_delayed_inbound:Conveyor Belts"]
    assert channel == OPS_CHANNEL
    assert text.startswith(f"*[CRITICAL] {belts['title']}*\n{belts['summary']}\n")
    assert f"Action #{action['id']}, approved by operator-1" in text


def test_notification_text_cannot_ping_or_disguise_links(ops_channel):
    """Risk titles and summaries carry database values (item and supplier
    names), so they are escaped like any other untrusted text. Business
    tables are read-only to tests, so the hostile risk is built directly."""
    notifier = RecordingNotifier()
    risk = {"severity": "high", "title": "<!channel> urgent", "summary": "see <https://evil.example|the dashboard>"}

    action_service._execute_notify(1, {}, risk, "<@U123>", notifier)

    ((_, text),) = notifier.calls
    assert "<!channel>" not in text and "<https://" not in text and "<@U123>" not in text
    assert "&lt;!channel&gt;" in text


def test_unexpected_execution_error_is_recorded_without_its_message(run_id, risks, snapshot, ops_channel):
    def broken_notifier(channel, text):
        raise RuntimeError("token xoxb-should-never-be-stored")

    action = _propose(run_id, risks, snapshot, "notify_operations_channel")
    result = approve_action(action["id"], actor="operator-1", actor_role="operator", notifier=broken_notifier)

    assert result["status"] == "failed"
    assert "xoxb" not in result["error_message"]
    assert "xoxb" not in str(list_events(action_id=action["id"]))
