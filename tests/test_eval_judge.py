"""The judge's deterministic parts: job building, parsing, caching by
version, agreement statistics. No model calls."""

import json

from evals import agreement, judge
from evals.agreement import cohen_kappa, compare
from evals.scorers import _judge_fields


def _transcript(**overrides):
    t = {"kind": "analyst", "case_id": "a", "repeat": 1,
         "risk": {"risk_key": "k", "risk_type": "supplier_unreliable", "title": "t", "supplier_names": ["Acme"]},
         "analysis": {"root_cause": "Acme is late.", "evidence": ["PO 1"], "confidence": "high"},
         "tool_calls": [{"name": "get_supplier_performance", "arguments": "{}", "output": '[{"supplier_name": "Acme"}]'}],
         "proposals_raw": [{"action_type": "escalate_supplier_delay",
                            "params": {"supplier_name": "Acme", "purchase_order_ids": [1], "subject": "S", "body": "B"}}]}
    return {**t, **overrides}


def test_jobs_cover_the_analysis_and_one_escalation_draft():
    jobs = judge.jobs([_transcript(), {"kind": "scenario"}, _transcript(case_id="b", analysis=None)])
    assert [j["key"] for j in jobs] == ["a#1:analysis", "a#1:tone"]
    # The judge sees the tool results the analyst saw (judge version 2).
    assert "get_supplier_performance" in jobs[0]["input"] and "TOOL RESULTS" in jobs[0]["input"]
    # It is never told the expected category.
    assert "root_cause_category" not in jobs[0]["input"]
    assert jobs[1]["input"] == "Subject: S\n\nB"


def test_tone_uses_the_stored_draft_and_ignores_cached_raw_tone():
    stored = {"event": "action_proposed", "action_type": "escalate_supplier_delay",
              "params": {"subject": "PO 1", "body": "Please confirm.", "request": "confirm_new_date"}}
    jobs = judge.jobs([_transcript(evidence_check=None, validation=[stored])])
    assert jobs[1]["input"] == "Subject: PO 1\n\nPlease confirm."
    assert jobs[1]["key"] != "a#1:tone"
    judgments = {"a#1:tone": {"result": {"appropriate": False}},
                 jobs[1]["key"]: {"result": {"appropriate": True}}}
    row = {"case_id": "a", "repeat": 1, "evidence_level": None, "escalation": {"written_by": "code"}}
    assert _judge_fields(row, judgments)["judge_tone_ok"] is True
    assert _judge_fields({**row, "escalation": None}, judgments)["judge_tone_ok"] is None
    grades = [{"case_id": "a", "repeat": 1, "tone_appropriate": True}]
    assert compare(grades, judgments)["dimensions"]["tone_appropriate"]["agreement"] == 1


def test_no_tone_job_for_an_unstored_stage6_draft():
    jobs = judge.jobs([_transcript(evidence_check=None, validation=[])])
    assert [j["task"] for j in jobs] == ["analysis"]


def test_judge_reply_parsing_tolerates_fences_and_rejects_prose():
    assert judge._json_object('```json\n{"category": "x", "unfaithful": []}\n```') == {"category": "x", "unfaithful": []}
    assert judge._json_object("I think it is fine.") is None


def test_cached_judgments_from_another_version_are_ignored(tmp_path):
    rows = [{"key": "a#1:analysis", "judge_version": judge.JUDGE_VERSION, "result": {"category": "x"}},
            {"key": "b#1:analysis", "result": {"category": "y"}}]  # no version = version 1
    (tmp_path / "judge.jsonl").write_text("\n".join(json.dumps(r) for r in rows))
    assert set(judge.load_judgments(tmp_path)) == {"a#1:analysis"}


def test_cohen_kappa():
    assert cohen_kappa([(True, True), (False, False)]) == 1.0
    assert cohen_kappa([(True, True)] * 4) is None  # one label: undefined
    # 80% raw agreement on a lopsided set is only moderate agreement.
    pairs = [(True, True)] * 7 + [(False, False)] + [(False, True), (True, False)]
    assert cohen_kappa(pairs) == 0.375


def test_agreement_needs_enough_items_and_both_thresholds():
    hand = [{"case_id": f"c{i}", "repeat": 1, "category": "x", "faithful": i % 2 == 0} for i in range(16)]
    judgments = {f"c{i}#1:analysis": {"result": {"category": "x", "unfaithful": [] if i % 2 == 0 else ["q"]}}
                 for i in range(16)}
    dims = compare(hand, judgments)["dimensions"]
    assert dims["faithful"] == {"items": 16, "agreement": 1.0, "kappa": 1.0, "trusted": True}
    assert dims["category"]["trusted"] is False  # one label only: kappa undefined
    few = compare(hand[:10], judgments)["dimensions"]["faithful"]
    assert few["trusted"] is False and few["items"] == 10


def test_judge_fields_compare_against_the_expected_category():
    judgments = {"a#1:analysis": {"result": {"category": "overdue_purchase_order", "unfaithful": ["x"]}},
                 "a#1:tone": {"result": {"appropriate": True}}}
    fields = _judge_fields({"case_id": "a", "repeat": 1, "expected_category": "overdue_purchase_order"}, judgments)
    assert fields == {"judge_category": "overdue_purchase_order", "judge_category_correct": True,
                      "judge_unfaithful": ["x"], "judge_tone_ok": True}


def test_recorded_agreement_marks_faithfulness_and_tone_untrusted():
    # The committed result of the stage 4 check (ch 18 §7). If a new check
    # changes this, the docs must change with it.
    recorded = agreement.load_agreement()["dimensions"]
    assert recorded["category"]["trusted"] is True
    assert recorded["faithful"]["trusted"] is False
    assert recorded["tone_appropriate"]["trusted"] is False
