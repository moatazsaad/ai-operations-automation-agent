"""The code-computed evidence indicator that replaces the model's
confidence in the risk review UI (ch 17, ch 18 stage 6).

Expected values come from seed.sql: Acme Robotics has 4 POs, 2 delayed;
Steel Brackets has 5 on hand, reorder point 20, safety stock 10.
"""

import pytest

from app.services import evidence_service
from app.services.fact_base_service import build_fact_base
from app.services.risk_service import build_risk_register


@pytest.fixture(scope="module")
def facts():
    return build_fact_base()


@pytest.fixture(scope="module")
def register():
    return {risk["risk_key"]: risk for risk in build_risk_register()}


def _check(register, facts, key, root_cause, evidence=(), proposals=(), lookup_made=True):
    return evidence_service.check_analysis(
        register[key], {"root_cause": root_cause, "evidence": list(evidence), "confidence": "high"},
        list(proposals), lookup_made=lookup_made, facts=facts,
    )


def test_true_figures_with_a_lookup_are_checked(facts, register):
    result = _check(register, facts, "supplier_unreliable:Acme Robotics",
                    "Acme Robotics has 2 delayed POs out of 4 and a 50% on-time rate.")
    assert result["level"] == "checked"
    assert result["flagged"] == [] and result["figures_checked"] >= 3


def test_a_wrong_figure_is_conflicting_and_listed(facts, register):
    # The live validation's wrong denominator, verbatim shape.
    result = _check(register, facts, "supplier_unreliable:Acme Robotics",
                    "Acme Robotics has 2 delayed POs out of 3.")
    assert result["level"] == "conflicting"
    assert [(f["where"], f["text"], f["status"]) for f in result["flagged"]] == [
        ("Root cause", "out of 3", "contradicted")]
    assert result["reasons"][0] == "1 statement(s) conflict with the data"


def test_a_claimed_action_in_a_rationale_is_conflicting(facts, register):
    result = _check(register, facts, "inventory_delayed_inbound:Steel Brackets",
                    "Inbound POs from Acme Robotics are late.",
                    proposals=[{"action_type": "raise_reorder_requisition", "params": {"justification": "x"},
                                "rationale": "A requisition has been raised for 25 units."}])
    assert result["level"] == "conflicting"
    assert result["flagged"][0]["where"] == "Rationale (raise_reorder_requisition)"
    assert result["flagged"][0]["status"] == "claimed_action"


def test_no_lookup_or_an_unknown_figure_limits_the_level(facts, register):
    key = "inventory_delayed_inbound:Steel Brackets"
    assert _check(register, facts, key, "Stock is 5, below the reorder point of 20.",
                  lookup_made=False)["level"] == "limited"
    unknown = _check(register, facts, key, "Stock is 5 and 37 units are on order.")
    assert unknown["level"] == "limited" and unknown["flagged"][0]["status"] == "unsupported"
    # A stub reasoner can't say whether it looked anything up: no effect.
    assert _check(register, facts, key, "Stock is 5.", lookup_made=None)["level"] == "checked"


def test_data_gaps_limit_the_level(facts, register):
    risk = {**register["inventory_delayed_inbound:Steel Brackets"],
            "data_quality_issues": ["Safety stock is missing, so a recommended order quantity can't be computed."]}
    result = evidence_service.check_analysis(risk, {"root_cause": "Stock is 5.", "evidence": []}, [],
                                             lookup_made=True, facts=facts)
    assert result["level"] == "limited" and "The data has 1 gap(s) for this risk" in result["reasons"]


@pytest.mark.parametrize("name, row", [
    ("get_low_stock_items", {"item_name": "Steel Brackets", "current_stock": 5}),
    ("get_reorder_recommendations", {"item_name": "Steel Brackets", "current_stock": 5}),
    ("get_top_delayed_suppliers", {"supplier_name": "Acme Robotics", "delayed_po_count": 2}),
    ("get_procurement_spend_by_supplier", {"supplier_name": "Summit Materials", "total_spend": 120.0}),
    ("get_delayed_purchase_orders", {"purchase_order_id": 1, "expected_delivery_date": "2026-01-10"}),
])
def test_procurement_lookup_requires_relevant_data(register, name, row):
    call = {"name": name, "output": [row]}
    assert evidence_service.has_supporting_lookup(register["inventory_delayed_inbound:Steel Brackets"], [call])
    assert not evidence_service.has_supporting_lookup(register["inventory_no_inbound:Hydraulic Hoses"], [call])


@pytest.mark.parametrize("call", [
    {"name": "get_delayed_purchase_orders", "output": {"purchase_order_id": 1}},
    {"name": "get_supplier_performance", "isError": True,
     "output": {"supplier_name": "Acme Robotics", "total_purchase_orders": 4}},
    {"name": "get_supplier_performance",
     "output": {"success": False, "supplier_name": "Acme Robotics", "total_purchase_orders": 4}},
    {"name": "get_supplier_performance", "output": {"type": "text", "isError": True,
     "text": '{"supplier_name": "Acme Robotics", "total_purchase_orders": 4}'}},
])
def test_incomplete_or_failed_results_do_not_count_even_with_a_matching_entity(register, call):
    assert not evidence_service.has_supporting_lookup(register["supplier_unreliable:Acme Robotics"], [call])


def test_untrusted_proposal_shapes_are_tolerated(facts, register):
    result = _check(register, facts, "supplier_unreliable:Acme Robotics", "Acme is late.",
                    proposals=["junk", {"action_type": "<script>", "rationale": 5, "params": "x"},
                               {"action_type": "flag_supplier_for_review", "params": {"reason": "Acme has 9 delayed POs."},
                                "rationale": "ok"}])
    assert [f["where"] for f in result["flagged"]] == ["Reason (flag_supplier_for_review)"]


def test_output_is_capped(facts, register):
    text = " ".join(f"Acme Robotics has {n} delayed POs." for n in range(100, 140))
    result = _check(register, facts, "supplier_unreliable:Acme Robotics", text)
    assert result["flagged_total"] == 40 and len(result["flagged"]) == evidence_service.MAX_FLAGGED
