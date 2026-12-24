"""Tests for app/services/risk_service.py.

Two halves:
- the full register against seed.sql, with every expected value derived by
  reading the seed file (PO ids are insertion order, 1-14)
- the pure rule functions against hand-built snapshots, for shapes the
  seed data doesn't contain
"""

import random

import pytest

from app.services import risk_service
from app.services.risk_service import (
    INVENTORY_DELAYED_INBOUND,
    INVENTORY_INBOUND_ON_SCHEDULE,
    INVENTORY_INBOUND_UNSCHEDULED,
    INVENTORY_NO_INBOUND,
    LOW_STOCK,
    PO_CRITICALLY_OVERDUE,
    STOCKOUT,
    SUPPLIER_UNRELIABLE,
    build_risk_register,
    detect_risks,
    prioritize,
    qualified_suppliers,
)


@pytest.fixture(scope="module")
def register():
    return build_risk_register()


def _by_key(register):
    return {risk["risk_key"]: risk for risk in register}


# --- The register against seed data -----------------------------------------


def test_register_order_matches_seed_data(register):
    # Check the order too. Only the first few risks get model time.
    assert [risk["risk_key"] for risk in register] == [
        "inventory_no_inbound:Hydraulic Hoses",            # critical, stockout first
        "inventory_delayed_inbound:Conveyor Belts",        # critical, sole source
        "supplier_unreliable:Acme Robotics",               # high, $3,500 exposure
        "inventory_delayed_inbound:Steel Brackets",        # high, $2,500 exposure
        "supplier_unreliable:Nimbus Components",           # medium, $3,000
        "inventory_no_inbound:Packaging Film",             # medium, tie -> key order
        "inventory_no_inbound:Safety Gloves",              # medium
    ]


def test_stockout_is_distinguished_from_low_stock(register):
    risks = _by_key(register)

    hoses = risks["inventory_no_inbound:Hydraulic Hoses"]
    assert hoses["inventory_status"] == STOCKOUT
    assert hoses["current_stock"] == 0
    assert hoses["title"].startswith("Stockout:")
    assert hoses["severity"] == "critical"

    for key in (
        "inventory_delayed_inbound:Conveyor Belts",
        "inventory_delayed_inbound:Steel Brackets",
        "inventory_no_inbound:Packaging Film",
        "inventory_no_inbound:Safety Gloves",
    ):
        assert risks[key]["inventory_status"] == LOW_STOCK
        assert risks[key]["title"].startswith("Low stock:")


def test_sole_source_delayed_item_is_critical(register):
    belts = _by_key(register)["inventory_delayed_inbound:Conveyor Belts"]

    assert belts["severity"] == "critical"
    assert belts["purchase_order_ids"] == [8]
    assert belts["supplier_names"] == ["Falcon Logistics"]
    assert belts["qualified_suppliers"] == []
    assert belts["value_at_risk"] == pytest.approx(5000.0)
    assert belts["urgency_days"] == 25
    assert belts["recommended_order_quantity"] == 11  # 10 + 4 - 3
    assert "no alternative supplier" in belts["title"]


def test_delayed_item_with_an_alternative_supplier_is_high_not_critical(register):
    brackets = _by_key(register)["inventory_delayed_inbound:Steel Brackets"]

    assert brackets["severity"] == "high"
    assert brackets["purchase_order_ids"] == [1, 2]
    assert brackets["supplier_names"] == ["Acme Robotics"]
    # Summit delivered Steel Brackets on time and has nothing delayed for it.
    assert brackets["qualified_suppliers"] == ["Summit Materials"]
    assert brackets["value_at_risk"] == pytest.approx(2500.0)
    assert brackets["urgency_days"] == 10


def test_items_without_inbound_orders(register):
    risks = _by_key(register)

    film = risks["inventory_no_inbound:Packaging Film"]
    assert film["severity"] == "medium"              # gap 8 < reorder point 15
    assert film["recommended_order_quantity"] == 8
    assert film["qualified_suppliers"] == ["Blue Ridge Supplies"]
    assert film["purchase_order_ids"] == []
    assert film["value_at_risk"] == 0.0

    gloves = risks["inventory_no_inbound:Safety Gloves"]
    assert gloves["recommended_order_quantity"] == 2
    # Orion has a delayed PO, but for Industrial Bolts, not gloves.
    assert gloves["qualified_suppliers"] == ["Orion Parts"]

    hoses = risks["inventory_no_inbound:Hydraulic Hoses"]
    assert hoses["recommended_order_quantity"] == 9
    assert hoses["qualified_suppliers"] == []        # never delivered by anyone


def test_supplier_reliability_risks(register):
    risks = _by_key(register)

    acme = risks["supplier_unreliable:Acme Robotics"]
    assert acme["severity"] == "high"                # 20.1% of spend >= 15%
    assert acme["supplier_on_time_rate"] == pytest.approx(50.0)
    assert acme["supplier_spend_share"] == pytest.approx(20.1)
    assert acme["value_at_risk"] == pytest.approx(3500.0)  # 7000 * (1 - 0.5)
    assert acme["purchase_order_ids"] == [1, 2]

    nimbus = risks["supplier_unreliable:Nimbus Components"]
    assert nimbus["severity"] == "medium"            # 8.6% of spend
    assert nimbus["supplier_on_time_rate"] == pytest.approx(0.0)
    assert nimbus["purchase_order_ids"] == [9]


def test_supplier_without_delivery_history_is_not_flagged_for_reliability(register):
    # Falcon has never delivered, so it has no on-time rate. Its problem
    # surfaces through the Conveyor Belts risk instead.
    assert "supplier_unreliable:Falcon Logistics" not in _by_key(register)


def test_reliable_suppliers_are_not_flagged(register):
    keys = _by_key(register)
    for name in ("Blue Ridge Supplies", "Orion Parts", "Summit Materials"):
        assert f"supplier_unreliable:{name}" not in keys


def test_healthy_inventory_produces_no_risk(register):
    items = {risk["item_name"] for risk in register if risk["inventory_status"]}
    assert items.isdisjoint({"Circuit Boards", "Industrial Bolts", "LED Modules", "Pallet Wrap"})


def test_overdue_po_already_covered_by_an_inventory_risk_is_not_repeated(register):
    # PO #8 is 25 days late (> 14) but is the Conveyor Belts risk.
    assert not [risk for risk in register if risk["risk_type"] == PO_CRITICALLY_OVERDUE]


def test_every_risk_explains_its_exposure_figure(register):
    for risk in register:
        assert risk["value_at_risk_basis"]
        assert risk["value_at_risk"] >= 0


# --- Pure rules on hand-built snapshots -------------------------------------


def _supplier(name, delivered=2, on_time=2, spend=1000.0, undated=0):
    # Same rate rule as fetch_supplier_performance: undated deliveries
    # are left out of the denominator.
    return {
        "supplier_name": name,
        "total_purchase_orders": delivered,
        "delayed_purchase_orders": 0,
        "delivered_purchase_orders": delivered,
        "on_time_deliveries": on_time,
        "total_spend": spend,
        "on_time_delivery_rate": round(on_time / ((delivered - undated) or 1) * 100, 2),
        "deliveries_without_due_date": undated,
    }


def _po(po_id, supplier, item, days_late, delayed=True, amount=100.0):
    return {
        "purchase_order_id": po_id,
        "supplier_name": supplier,
        "item_name": item,
        "expected_delivery_date": "2026-01-01",
        "total_amount": amount,
        "is_delayed": delayed,
        "days_late": days_late if delayed else 0,
    }


def _undated_po(po_id, supplier, item, amount=100.0):
    # The shape load_snapshot() gives a PO with a NULL expected date.
    return {
        "purchase_order_id": po_id,
        "supplier_name": supplier,
        "item_name": item,
        "expected_delivery_date": None,
        "total_amount": amount,
        "is_delayed": None,
        "days_late": None,
    }


def _item(name, stock, reorder=10, safety=5):
    return {"item_name": name, "category": "Test", "current_stock": stock, "reorder_point": reorder, "safety_stock": safety}


def _snapshot(inventory=(), pos=(), delivered=(), suppliers=()):
    return {
        "inventory": list(inventory),
        "open_purchase_orders": list(pos),
        "delivered_pairs": list(delivered),
        "suppliers": list(suppliers),
    }


def test_low_stock_with_inbound_on_schedule_is_low_severity():
    snap = _snapshot(
        inventory=[_item("Widget", 4)],
        pos=[_po(1, "Good Co", "Widget", 0, delayed=False, amount=300.0)],
        suppliers=[_supplier("Good Co")],
    )
    (risk,) = detect_risks(snap)

    assert risk["risk_type"] == INVENTORY_INBOUND_ON_SCHEDULE
    assert risk["severity"] == "low"
    assert risk["value_at_risk"] == pytest.approx(300.0)


def test_stockout_with_inbound_on_schedule_is_still_high():
    snap = _snapshot(
        inventory=[_item("Widget", 0)],
        pos=[_po(1, "Good Co", "Widget", 0, delayed=False)],
        suppliers=[_supplier("Good Co")],
    )
    (risk,) = detect_risks(snap)

    assert risk["inventory_status"] == STOCKOUT
    assert risk["severity"] == "high"


def test_stockout_with_delayed_inbound_is_critical_even_with_an_alternative():
    snap = _snapshot(
        inventory=[_item("Widget", 0)],
        pos=[_po(1, "Late Co", "Widget", 5)],
        delivered=[("Widget", "Good Co")],
        suppliers=[_supplier("Late Co"), _supplier("Good Co")],
    )
    (risk,) = detect_risks(snap)

    assert risk["risk_type"] == INVENTORY_DELAYED_INBOUND
    assert risk["qualified_suppliers"] == ["Good Co"]
    assert risk["severity"] == "critical"


def test_low_stock_with_large_gap_and_no_inbound_is_high():
    # recommended quantity 10 + 5 - 2 = 13 >= reorder point 10
    (risk,) = detect_risks(_snapshot(inventory=[_item("Widget", 2)]))

    assert risk["risk_type"] == INVENTORY_NO_INBOUND
    assert risk["severity"] == "high"


def test_isolated_overdue_po_is_its_own_risk():
    snap = _snapshot(pos=[_po(7, "Late Co", "Healthy Item", 20, amount=900.0)], suppliers=[_supplier("Late Co")])
    (risk,) = detect_risks(snap)

    assert risk["risk_type"] == PO_CRITICALLY_OVERDUE
    assert risk["risk_key"] == "po_critically_overdue:PO-7"
    assert risk["severity"] == "high"
    assert risk["value_at_risk"] == pytest.approx(900.0)


def test_po_exactly_at_the_overdue_threshold_is_not_flagged():
    days = risk_service.RISK_THRESHOLDS["po_overdue_days"]
    snap = _snapshot(pos=[_po(7, "Late Co", "Healthy Item", days)], suppliers=[_supplier("Late Co")])

    assert detect_risks(snap) == []


def test_qualified_suppliers_exclude_late_and_unreliable_and_inexperienced():
    snap = _snapshot(
        pos=[_po(1, "Late Co", "Widget", 3)],
        delivered=[("Widget", "Late Co"), ("Widget", "Flaky Co"), ("Widget", "Good Co"), ("Other", "New Co")],
        suppliers=[
            _supplier("Late Co"),
            _supplier("Flaky Co", delivered=4, on_time=1),  # 25% on time
            _supplier("Good Co"),
            _supplier("New Co"),  # never delivered a Widget
        ],
    )

    assert qualified_suppliers(snap, "Widget") == ["Good Co"]


def test_zero_total_spend_does_not_divide_by_zero():
    snap = _snapshot(suppliers=[_supplier("Flaky Co", delivered=2, on_time=0, spend=0.0)])
    (risk,) = detect_risks(snap)

    assert risk["risk_type"] == SUPPLIER_UNRELIABLE
    assert risk["supplier_spend_share"] == 0.0
    assert risk["severity"] == "medium"


def test_empty_snapshot_has_no_risks():
    assert detect_risks(_snapshot()) == []


def test_prioritize_is_independent_of_input_order(register):
    shuffled = list(register)
    random.Random(7).shuffle(shuffled)

    assert prioritize(shuffled) == register


def test_seed_data_has_no_data_quality_issues(register):
    assert all(risk["data_quality_issues"] == [] for risk in register)


# --- Missing values (appendix B 4.13) ----------------------------------------
# The configured database allows NULL safety stock and expected delivery
# dates. These used to raise TypeError in the register; now each is kept as
# None, treated as unknown, and named in data_quality_issues.


def test_missing_safety_stock_is_flagged_not_guessed():
    (risk,) = detect_risks(_snapshot(inventory=[_item("Widget", 2, safety=None)]))

    assert risk["risk_type"] == INVENTORY_NO_INBOUND
    assert risk["safety_stock"] is None
    assert risk["recommended_order_quantity"] is None
    assert risk["data_quality_issues"] == [
        "Safety stock is missing for Widget, so the recommended order quantity can't be computed."
    ]
    assert "None" not in risk["summary"]
    assert "safety stock missing; recommended order quantity unknown" in risk["summary"]


def test_missing_safety_stock_does_not_downgrade_severity():
    # With a safety stock of 0 the gap (10 - 9 = 1) would be medium; an
    # unsizeable gap stays high rather than being assumed small.
    (risk,) = detect_risks(_snapshot(inventory=[_item("Widget", 9, safety=None)]))
    assert risk["severity"] == "high"

    (stockout,) = detect_risks(_snapshot(inventory=[_item("Widget", 0, safety=None)]))
    assert stockout["severity"] == "critical"


def test_undated_inbound_po_is_not_called_on_schedule():
    snap = _snapshot(
        inventory=[_item("Widget", 4)],
        pos=[_undated_po(3, "Good Co", "Widget", amount=250.0)],
        suppliers=[_supplier("Good Co")],
    )
    (risk,) = detect_risks(snap)

    assert risk["risk_type"] == INVENTORY_INBOUND_UNSCHEDULED
    assert risk["severity"] == "medium"
    assert risk["purchase_order_ids"] == [3]
    assert risk["value_at_risk"] == pytest.approx(250.0)
    assert risk["urgency_days"] == 0
    assert risk["data_quality_issues"] == [
        "PO #3 from Good Co has no expected delivery date, so whether it is late is unknown."
    ]


def test_undated_po_for_a_stockout_is_high():
    snap = _snapshot(inventory=[_item("Widget", 0)], pos=[_undated_po(3, "Good Co", "Widget")], suppliers=[_supplier("Good Co")])
    (risk,) = detect_risks(snap)
    assert risk["severity"] == "high"


def test_delayed_po_still_wins_and_the_undated_one_is_flagged():
    snap = _snapshot(
        inventory=[_item("Widget", 4)],
        pos=[_po(1, "Late Co", "Widget", 5), _undated_po(2, "Good Co", "Widget")],
        suppliers=[_supplier("Late Co"), _supplier("Good Co")],
    )
    (risk,) = detect_risks(snap)

    assert risk["risk_type"] == INVENTORY_DELAYED_INBOUND
    assert risk["purchase_order_ids"] == [1]
    assert len(risk["data_quality_issues"]) == 1 and "PO #2" in risk["data_quality_issues"][0]


def test_undated_po_is_never_an_overdue_risk():
    snap = _snapshot(pos=[_undated_po(9, "Good Co", "Healthy Item")], suppliers=[_supplier("Good Co")])
    assert detect_risks(snap) == []


def test_undated_deliveries_do_not_make_a_supplier_unreliable():
    # 2 delivered, both without a due date: no measurable rate, no risk.
    assert detect_risks(_snapshot(suppliers=[_supplier("Good Co", delivered=2, on_time=0, undated=2)])) == []


def test_undated_deliveries_are_named_on_a_supplier_risk():
    # 3 delivered: 1 undated, 2 dated of which 0 on time.
    (risk,) = detect_risks(_snapshot(suppliers=[_supplier("Flaky Co", delivered=3, on_time=0, undated=1)]))

    assert risk["risk_type"] == SUPPLIER_UNRELIABLE
    assert "0 of 2 delivered POs on time" in risk["summary"]
    assert risk["data_quality_issues"] == [
        "1 delivered PO(s) from Flaky Co have no expected delivery date and are left out of the on-time rate."
    ]


def test_supplier_with_only_undated_deliveries_is_not_qualified():
    snap = _snapshot(delivered=[("Widget", "Good Co")], suppliers=[_supplier("Good Co", delivered=1, on_time=0, undated=1)])
    assert qualified_suppliers(snap, "Widget") == []
