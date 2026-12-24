"""The risk review orchestrator (app/workflows/risk_review.py), end to end
against the seed data, with a StubReasoner in place of the model.

No network, no LLM: the stub returns canned analyses per risk_key, can
raise or stall for a given risk, and counts its "model calls". Everything
else - detection, ranking, proposal validation, persistence, audit - is the
real code against the real test database.

Seed register order (see test_risk_service.py):
  1 Hydraulic Hoses  2 Conveyor Belts  3 Acme Robotics  4 Steel Brackets
  5 Nimbus Components  6 Packaging Film  7 Safety Gloves
"""

import asyncio
import json

import pytest

from app.services import risk_service
from app.services.action_service import list_actions
from app.services.audit_service import list_events
from app.services.review_run_service import get_run, list_runs
from app.workflows.reasoners import ReasonerError, RiskAnalysis
from app.workflows.risk_review import run_risk_review

pytestmark = pytest.mark.usefixtures("clean_agent_tables")

HOSES = "inventory_no_inbound:Hydraulic Hoses"
BELTS = "inventory_delayed_inbound:Conveyor Belts"
ACME = "supplier_unreliable:Acme Robotics"
BRACKETS = "inventory_delayed_inbound:Steel Brackets"

GOOD_ANALYSES = {
    HOSES: {
        "root_cause": "Item is out of stock and was never ordered.",
        "evidence": ["current_stock is 0", "no purchase order history"],
        "confidence": "high",
        "proposed_actions": [
            {"action_type": "raise_reorder_requisition",
             "params": {"item_name": "Hydraulic Hoses", "quantity": 9, "justification": "Zero on hand."},
             "rationale": "Restore stock to reorder point plus safety stock."},
        ],
    },
    BELTS: {
        "root_cause": "Sole supplier Falcon Logistics is 25 days late on the only inbound PO.",
        "evidence": ["PO #8 expected 25 days ago", "no qualified alternative supplier"],
        "confidence": "high",
        "proposed_actions": [
            {"action_type": "escalate_supplier_delay",
             "params": {"supplier_name": "Falcon Logistics", "purchase_order_ids": [8],
                        "request": "confirm_new_date"},
             "rationale": "Only source of supply."},
        ],
    },
    BRACKETS: {
        "root_cause": "Acme Robotics is late on both inbound POs; Summit has delivered this item on time.",
        "evidence": ["PO #1 10 days late", "PO #2 5 days late", "Summit Materials qualified"],
        "confidence": "medium",
        "proposed_actions": [
            {"action_type": "recommend_alternative_supplier",
             "params": {"item_name": "Steel Brackets", "current_supplier_name": "Acme Robotics",
                        "alternative_supplier_name": "Summit Materials"},
             "rationale": "A qualified alternative exists."},
            # Invalid: Blue Ridge has never delivered Steel Brackets.
            {"action_type": "recommend_alternative_supplier",
             "params": {"item_name": "Steel Brackets", "current_supplier_name": "Acme Robotics",
                        "alternative_supplier_name": "Blue Ridge Supplies"},
             "rationale": "Cheaper."},
        ],
    },
}


class StubReasoner:
    def __init__(self, analyses=None, fail=(), stall=(), default=None):
        self.analyses = analyses if analyses is not None else GOOD_ANALYSES
        self.fail = set(fail)
        self.stall = set(stall)
        self.default = default
        self.llm_calls = 0
        self.seen = []

    async def analyze(self, risk):
        self.seen.append(risk["risk_key"])
        self.llm_calls += 1
        if risk["risk_key"] in self.fail:
            raise ReasonerError("Model call failed (APIError)")
        if risk["risk_key"] in self.stall:
            await asyncio.sleep(10)
        data = self.analyses.get(risk["risk_key"], self.default)
        if data is None:
            data = {"root_cause": "Nothing more to add.", "evidence": [], "confidence": "low", "proposed_actions": []}
        return RiskAnalysis.model_validate(data)


def _review(reasoner, **kwargs):
    return asyncio.run(run_risk_review(reasoner, actor="operator-1", actor_role="operator", **kwargs))


def _finding(run, risk_key):
    return next(f for f in run["findings"] if f["risk"]["risk_key"] == risk_key)


def test_full_review_records_every_risk_and_proposes_validated_actions():
    reasoner = StubReasoner()
    run = _review(reasoner, max_risks=5)

    assert run["status"] == "completed"
    assert run["reasoning_status"] == "complete"
    assert run["risk_count"] == 7
    assert run["analyzed_count"] == 5
    assert run["llm_calls"] == 5
    # Only the top 5 are sent to the model, in register order.
    assert reasoner.seen == [HOSES, BELTS, ACME, BRACKETS, "supplier_unreliable:Nimbus Components"]
    # ...but all 7 are in the stored findings.
    assert [f["rank"] for f in run["findings"]] == [1, 2, 3, 4, 5, 6, 7]
    assert _finding(run, "inventory_no_inbound:Safety Gloves")["analysis_status"] == "not_selected"

    actions = {a["action_type"]: a for a in list_actions(run_id=run["id"])}
    assert set(actions) == {"raise_reorder_requisition", "escalate_supplier_delay", "recommend_alternative_supplier"}
    assert all(a["status"] == "proposed" for a in actions.values())
    assert actions["recommend_alternative_supplier"]["params"]["alternative_supplier_name"] == "Summit Materials"


def test_analysis_is_stored_on_the_finding():
    run = _review(StubReasoner(), max_risks=2)
    belts = _finding(run, BELTS)

    assert belts["analysis_status"] == "analyzed"
    assert belts["analysis"]["confidence"] == "high"
    assert "PO #8 expected 25 days ago" in belts["analysis"]["evidence"]
    assert len(belts["proposed_action_ids"]) == 1


def test_invalid_proposal_is_audited_and_the_valid_one_kept():
    run = _review(StubReasoner(), max_risks=4)

    brackets = _finding(run, BRACKETS)
    assert len(brackets["proposed_action_ids"]) == 1
    invalid = [e for e in list_events(run_id=run["id"]) if e["event_type"] == "action_proposal_invalid"]
    assert len(invalid) == 1
    assert "not qualified" in invalid[0]["detail"]["reason"]


def test_one_failed_analysis_makes_the_review_partial_not_failed():
    run = _review(StubReasoner(fail={BELTS}), max_risks=3)

    assert run["status"] == "completed"
    assert run["reasoning_status"] == "partial"
    assert run["analyzed_count"] == 2
    belts = _finding(run, BELTS)
    assert belts["analysis_status"] == "failed"
    assert belts["analysis_error"] == "Model call failed (APIError)"
    assert not belts["proposed_action_ids"]
    # The risks after the failure were still analysed.
    assert _finding(run, ACME)["analysis_status"] == "analyzed"


def test_model_unavailable_still_completes_with_the_deterministic_register():
    everything = {HOSES, BELTS, ACME, BRACKETS, "supplier_unreliable:Nimbus Components"}
    run = _review(StubReasoner(fail=everything), max_risks=5)

    assert run["status"] == "completed"
    assert run["reasoning_status"] == "unavailable"
    assert run["risk_count"] == 7
    assert list_actions(run_id=run["id"]) == []
    failed = [e for e in list_events(run_id=run["id"]) if e["event_type"] == "risk_analysis_failed"]
    assert len(failed) == 5


def test_a_stalled_analysis_times_out_and_the_rest_are_skipped():
    run = _review(StubReasoner(stall={HOSES}), max_risks=3, timeout_seconds=0.3)

    assert _finding(run, HOSES)["analysis_status"] == "failed"
    assert _finding(run, HOSES)["analysis_error"] == "Analysis timed out"
    assert _finding(run, BELTS)["analysis_status"] == "skipped"
    assert run["reasoning_status"] == "unavailable"


def test_malformed_proposal_object_is_audited_not_fatal():
    analyses = {HOSES: dict(GOOD_ANALYSES[HOSES], proposed_actions=[{"action_type": "raise_reorder_requisition"}])}
    run = _review(StubReasoner(analyses=analyses), max_risks=1)

    assert run["reasoning_status"] == "complete"
    assert list_actions(run_id=run["id"]) == []
    (invalid,) = [e for e in list_events(run_id=run["id"]) if e["event_type"] == "action_proposal_invalid"]
    assert invalid["detail"]["reason"] == "Proposal was not a valid action object"


def test_proposals_per_risk_are_capped():
    spam = [dict(GOOD_ANALYSES[HOSES]["proposed_actions"][0]) for _ in range(5)]
    analyses = {HOSES: dict(GOOD_ANALYSES[HOSES], proposed_actions=spam)}
    run = _review(StubReasoner(analyses=analyses), max_risks=1)

    events = [e["event_type"] for e in list_events(run_id=run["id"])]
    # 3 considered (the cap): 1 stored, 2 skipped as duplicates of it.
    assert events.count("action_proposed") == 1
    assert events.count("action_proposal_duplicate") == 2


def test_second_review_does_not_duplicate_open_actions():
    first = _review(StubReasoner(), max_risks=2)
    second = _review(StubReasoner(), max_risks=2)

    assert len(list_actions(run_id=first["id"])) == 2
    assert list_actions(run_id=second["id"]) == []
    duplicates = [e for e in list_events(run_id=second["id"]) if e["event_type"] == "action_proposal_duplicate"]
    assert len(duplicates) == 2


def test_audit_trail_brackets_the_review():
    run = _review(StubReasoner(), max_risks=1)
    events = [e["event_type"] for e in list_events(run_id=run["id"])]

    assert events == ["run_started", "risk_analyzed", "action_proposed", "run_completed"]
    completed = list_events(run_id=run["id"])[-1]
    assert completed["detail"]["reasoning_status"] == "complete"
    assert completed["detail"]["proposed_action_ids"] == run["findings"][0]["proposed_action_ids"]


def test_data_failure_marks_the_run_failed(monkeypatch):
    def broken():
        raise RuntimeError("database is down")

    monkeypatch.setattr("app.workflows.risk_review.load_snapshot", broken)
    run = _review(StubReasoner(), max_risks=1)

    assert run["status"] == "failed"
    assert run["error_code"] == "data_unavailable"
    assert [e["event_type"] for e in list_events(run_id=run["id"])] == ["run_started", "run_failed"]


def test_review_never_executes_anything(monkeypatch):
    def must_not_run(*args, **kwargs):
        raise AssertionError("an action executed during a review")

    # _execute is the single path to every executor in the catalog.
    monkeypatch.setattr("app.services.action_service._execute", must_not_run)

    run = _review(StubReasoner(), max_risks=5)

    assert {a["status"] for a in list_actions(run_id=run["id"])} == {"proposed"}


class RecordingNotifier:
    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail

    def __call__(self, channel, text):
        self.calls.append((channel, text))
        if self.fail:
            raise RuntimeError("slack is down")


def test_one_slack_notification_per_review_with_counts_only(monkeypatch):
    monkeypatch.setenv("SLACK_OPS_CHANNEL", "C-OPS")
    notifier = RecordingNotifier()

    run = _review(StubReasoner(), max_risks=5, notifier=notifier)

    ((channel, text),) = notifier.calls
    assert channel == "C-OPS"
    assert text == (
        f"*Risk review #{run['id']} completed:* 7 risks (2 critical). "
        "3 proposed actions awaiting operator approval in the dashboard."
    )
    # Counts only - no supplier or item names leave for Slack.
    for name in ("Falcon", "Acme", "Hydraulic", "Conveyor", "Summit"):
        assert name not in text
    assert [e["event_type"] for e in list_events(run_id=run["id"])][-1] == "run_notified"


def test_no_notification_when_nothing_awaits_approval(monkeypatch):
    monkeypatch.setenv("SLACK_OPS_CHANNEL", "C-OPS")
    notifier = RecordingNotifier()
    everything = {HOSES, BELTS, ACME, BRACKETS, "supplier_unreliable:Nimbus Components"}

    _review(StubReasoner(fail=everything), max_risks=5, notifier=notifier)
    # A second review re-proposes only duplicates, so it notifies nothing either.
    _review(StubReasoner(), max_risks=2, notifier=notifier)
    _review(StubReasoner(), max_risks=2, notifier=notifier)

    assert len(notifier.calls) == 1


def test_no_notification_without_a_channel():
    notifier = RecordingNotifier()

    _review(StubReasoner(), max_risks=2, notifier=notifier)

    assert notifier.calls == []


def test_slack_failure_is_audited_and_does_not_fail_the_review(monkeypatch):
    monkeypatch.setenv("SLACK_OPS_CHANNEL", "C-OPS")

    run = _review(StubReasoner(), max_risks=2, notifier=RecordingNotifier(fail=True))

    assert run["status"] == "completed"
    events = list_events(run_id=run["id"])
    assert events[-1]["event_type"] == "run_notification_failed"
    assert "slack is down" not in str(events[-1]["detail"])


def test_runs_are_listed_newest_first_without_findings():
    first = _review(StubReasoner(), max_risks=1)
    second = _review(StubReasoner(), max_risks=1)

    runs = list_runs()
    assert [r["id"] for r in runs] == [second["id"], first["id"]]
    assert "findings" not in runs[0]
    assert get_run(first["id"])["findings"]


def test_findings_are_a_snapshot_of_the_register():
    run = _review(StubReasoner(), max_risks=1)

    assert [f["risk"]["risk_key"] for f in run["findings"]] == [
        r["risk_key"] for r in risk_service.build_risk_register()
    ]


# --- Evidence check (Phase 3 stage 6; ch 17, ch 18) ----------------------------------------------
# seed.sql: Acme Robotics has 2 delayed POs (ids 1 and 2), so "9 delayed"
# is a count the data contradicts.

WRONG_ACME = {
    "root_cause": "Acme Robotics has 9 delayed purchase orders.",
    "evidence": [],
    "confidence": "high",
    "proposed_actions": [],
}


def test_each_analysed_finding_gets_an_evidence_check_and_others_none():
    run = _review(StubReasoner(), max_risks=2)

    for finding in run["findings"]:
        if finding["analysis_status"] == "analyzed":
            assert finding["evidence_check"]["level"] in {"conflicting", "limited", "checked"}
        else:
            assert finding["evidence_check"] is None


def test_a_contradicted_figure_is_flagged_for_the_approver():
    run = _review(StubReasoner(analyses={ACME: WRONG_ACME}), max_risks=3)

    check = _finding(run, ACME)["evidence_check"]
    assert check["level"] == "conflicting"
    assert [(f["where"], f["status"]) for f in check["flagged"]] == [("Root cause", "contradicted")]
    # The model's own confidence is still stored, for the eval.
    assert _finding(run, ACME)["analysis"]["confidence"] == "high"


def test_no_lookup_lowers_the_level_but_a_stub_does_not():
    class NoLookupReasoner(StubReasoner):
        async def analyze(self, risk):
            self.last_tool_calls = []
            return await super().analyze(risk)

    with_flag = _finding(_review(NoLookupReasoner(), max_risks=1), HOSES)["evidence_check"]
    assert "The analyst made no lookup beyond the risk summary" in with_flag["reasons"]
    assert with_flag["level"] != "checked"

    stub = _finding(_review(StubReasoner(), max_risks=1), HOSES)["evidence_check"]
    assert "The analyst made no lookup beyond the risk summary" not in stub["reasons"]


@pytest.mark.parametrize("output", [
    None, "", "Tool failed: timeout", "[]", "{}", '{"found":',
    '{"found": false, "item_name": "Hydraulic Hoses"}',
    '{"found": true, "item_name": "Hydraulic Hoses", "inventory": null, "purchase_orders": []}',
    '{"found": true, "item_name": "Other", "inventory": {"current_stock": 1}}',
    '{"error": "failed", "found": true, "item_name": "Hydraulic Hoses", "inventory": {"current_stock": 0}}',
])
def test_unsuccessful_or_unrelated_lookup_limits_saved_evidence(output):
    reasoner = StubReasoner(analyses={})
    reasoner.last_tool_calls = [{"name": "get_item_supply_chain", "output": output}]
    check = _finding(_review(reasoner, max_risks=1), HOSES)["evidence_check"]
    assert check["level"] == "limited"
    assert any("supporting data" in reason for reason in check["reasons"])


def test_real_mcp_result_after_a_failed_lookup_can_support_zero_stock():
    reasoner = StubReasoner(analyses={})
    chain = risk_service.fetch_item_supply_chain("Hydraulic Hoses")
    reasoner.last_tool_calls = [
        {"name": "get_item_supply_chain", "output": None},
        {"name": "get_item_supply_chain", "output": str({"type": "text", "text": json.dumps(chain)})},
    ]
    check = _finding(_review(reasoner, max_risks=1), HOSES)["evidence_check"]
    assert check["level"] == "checked"


@pytest.mark.parametrize("name, rows, expected", [
    ("get_supplier_performance", [{"supplier_name": "Other", "total_purchase_orders": 2}], "limited"),
    ("get_supplier_performance", [{"supplier_name": "Acme Robotics"}], "limited"),
    ("get_supplier_performance", [{"supplier_name": "Other", "total_purchase_orders": 2},
                                  {"supplier_name": "Acme Robotics", "total_purchase_orders": 4}], "checked"),
    ("get_delayed_purchase_orders", [{"purchase_order_id": 1, "days_late": 10}], "checked"),
    ("get_total_orders", [{"supplier_name": "Acme Robotics", "total_purchase_orders": 4}], "limited"),
])
def test_supplier_evidence_requires_a_matching_procurement_record(name, rows, expected):
    reasoner = StubReasoner(analyses={})
    reasoner.last_tool_calls = [{"name": name, "output": str([{"type": "text", "text": json.dumps(row)}
                                                             for row in rows])}]
    check = _finding(_review(reasoner, max_risks=3), ACME)["evidence_check"]
    assert check["level"] == expected


def test_lookup_failure_does_not_hide_contradictions():
    reasoner = StubReasoner(analyses={ACME: WRONG_ACME})
    reasoner.last_tool_calls = [{"name": "get_supplier_performance", "output": "[]"}]
    check = _finding(_review(reasoner, max_risks=3), ACME)["evidence_check"]
    assert check["level"] == "conflicting"
    assert any("supporting data" in reason for reason in check["reasons"])


def test_rejected_proposals_are_not_checked():
    # Blue Ridge is invalid (never delivered Steel Brackets), so this text
    # is never stored or shown, and must not be flagged.
    rejected = {"action_type": "recommend_alternative_supplier",
                "params": {"item_name": "Steel Brackets", "current_supplier_name": "Acme Robotics",
                           "alternative_supplier_name": "Blue Ridge Supplies"},
                "rationale": "Acme Robotics has 9 delayed purchase orders."}
    analyses = {BRACKETS: dict(GOOD_ANALYSES[BRACKETS], proposed_actions=[rejected])}
    run = _review(StubReasoner(analyses=analyses, default=None), max_risks=4)

    check = _finding(run, BRACKETS)["evidence_check"]
    assert _finding(run, BRACKETS)["proposed_action_ids"] == []
    assert not [f for f in check["flagged"] if f["where"].startswith("Rationale")]


def test_fact_base_failure_costs_only_the_indicator(monkeypatch):
    from app.workflows import risk_review

    def broken():
        raise RuntimeError("database went away")

    monkeypatch.setattr(risk_review, "build_fact_base", broken)
    run = _review(StubReasoner(), max_risks=2)

    assert run["status"] == "completed" and run["reasoning_status"] == "complete"
    assert all(f["evidence_check"] is None for f in run["findings"])
    assert list_actions(run_id=run["id"])


def test_checker_failure_costs_only_the_indicator(monkeypatch):
    from app.workflows import risk_review

    def broken(*args, **kwargs):
        raise ValueError("regex bug")

    monkeypatch.setattr(risk_review, "check_analysis", broken)
    run = _review(StubReasoner(), max_risks=2)

    assert run["reasoning_status"] == "complete"
    assert all(f["evidence_check"] is None for f in run["findings"])


def test_review_includes_source_facts_even_when_analyst_omits_them():
    empty = {"root_cause": "Review this risk.", "evidence": [], "confidence": "low"}
    run = _review(StubReasoner(analyses={ACME: empty, BRACKETS: empty}), max_risks=4)
    acme = " ".join(_finding(run, ACME)["analysis"]["evidence"])
    assert "Acme Robotics" in acme and "20.1% of spend" in acme
    assert "PO #1" in acme and "PO #2" in acme and "10 days late" in acme
    brackets = " ".join(_finding(run, BRACKETS)["analysis"]["evidence"])
    assert "Summit Materials" in brackets and "Acme Robotics" in brackets
    assert run["llm_calls"] == 4
    assert empty["evidence"] == []


@pytest.mark.parametrize("stock, safety, expected", [
    (4, 4, "equal to safety stock"), (8, 4, "above safety stock"),
    (2, 4, "below safety stock"), (2, None, "safety stock is missing"),
])
def test_source_facts_distinguish_inventory_thresholds(stock, safety, expected):
    from app.services.evidence_service import snapshot_evidence

    risk = dict(risk_type="inventory_inbound_on_schedule", item_name="Bolts", current_stock=stock,
                reorder_point=12, safety_stock=safety, purchase_order_ids=[6], urgency_days=0)
    text = " ".join(snapshot_evidence(risk))
    assert "below reorder point" in text and expected in text
    assert "PO #6" in text and "not yet due" in text
    assert "days late" not in text
