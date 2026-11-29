"""Integration tests for app/services/procurement_metrics_service.py
against the synthetic data in app/database/seed.sql (loaded into the
ai_ops_test database by tests/conftest.py).
"""

import pytest

from app.services.procurement_metrics_service import (
    fetch_delayed_purchase_orders,
    fetch_low_stock_items,
    fetch_procurement_spend_by_supplier,
    fetch_reorder_recommendations,
    fetch_supplier_performance,
    fetch_top_delayed_suppliers,
)

LOW_STOCK_ITEMS = {"Steel Brackets", "Packaging Film", "Conveyor Belts", "Safety Gloves", "Hydraulic Hoses"}


def test_low_stock_items_match_seed_data():
    items = fetch_low_stock_items()
    assert {item["item_name"] for item in items} == LOW_STOCK_ITEMS

    by_name = {item["item_name"]: item for item in items}
    assert by_name["Steel Brackets"]["category"] == "Hardware"
    assert by_name["Steel Brackets"]["current_stock"] == 5
    assert by_name["Steel Brackets"]["reorder_point"] == 20
    # boundary case: current_stock == reorder_point still counts as low stock
    assert by_name["Safety Gloves"]["current_stock"] == by_name["Safety Gloves"]["reorder_point"] == 8
    # an actual stockout is still "low stock" to this query - the risk
    # register is what tells the two apart (tests/test_risk_service.py)
    assert by_name["Hydraulic Hoses"]["current_stock"] == 0


def test_reorder_recommendations_match_seed_data():
    recs = fetch_reorder_recommendations()
    by_name = {rec["item_name"]: rec for rec in recs}

    assert set(by_name) == LOW_STOCK_ITEMS
    assert by_name["Steel Brackets"]["recommended_order_quantity"] == 25  # 20 + 10 - 5
    assert by_name["Packaging Film"]["recommended_order_quantity"] == 8  # 15 + 5 - 12
    assert by_name["Conveyor Belts"]["recommended_order_quantity"] == 11  # 10 + 4 - 3
    assert by_name["Safety Gloves"]["recommended_order_quantity"] == 2  # 8 + 2 - 8
    assert by_name["Hydraulic Hoses"]["recommended_order_quantity"] == 9  # 6 + 3 - 0


def test_delayed_purchase_orders_match_seed_data():
    delayed = fetch_delayed_purchase_orders()

    assert len(delayed) == 5
    supplier_counts = {}
    for po in delayed:
        supplier_counts[po["supplier_name"]] = supplier_counts.get(po["supplier_name"], 0) + 1
    assert supplier_counts == {
        "Acme Robotics": 2,
        "Falcon Logistics": 1,
        "Nimbus Components": 1,
        "Orion Parts": 1,
    }
    assert all(po["status"] == "automatically_detected_delay" for po in delayed)


def test_top_delayed_suppliers_ranking_and_severity():
    top = fetch_top_delayed_suppliers(limit=5)

    assert top == [
        {
            "supplier_name": "Acme Robotics",
            "delayed_po_count": 2,
            "average_days_delayed": 7.5,
            "max_days_delayed": 10,
        },
        {
            "supplier_name": "Falcon Logistics",
            "delayed_po_count": 1,
            "average_days_delayed": 25.0,
            "max_days_delayed": 25,
        },
        {
            "supplier_name": "Nimbus Components",
            "delayed_po_count": 1,
            "average_days_delayed": 3.0,
            "max_days_delayed": 3,
        },
        {
            "supplier_name": "Orion Parts",
            "delayed_po_count": 1,
            "average_days_delayed": 2.0,
            "max_days_delayed": 2,
        },
    ]


def test_top_delayed_suppliers_respects_limit():
    top = fetch_top_delayed_suppliers(limit=2)
    assert len(top) == 2
    assert top[0]["supplier_name"] == "Acme Robotics"


def test_supplier_performance_matches_seed_data():
    performance = {row["supplier_name"]: row for row in fetch_supplier_performance()}

    assert performance["Acme Robotics"]["total_purchase_orders"] == 4
    assert performance["Acme Robotics"]["delayed_purchase_orders"] == 2
    assert performance["Acme Robotics"]["delivered_purchase_orders"] == 2
    assert performance["Acme Robotics"]["on_time_deliveries"] == 1
    assert performance["Acme Robotics"]["total_spend"] == pytest.approx(7000.0)
    assert performance["Acme Robotics"]["on_time_delivery_rate"] == pytest.approx(50.0)

    assert performance["Blue Ridge Supplies"]["delayed_purchase_orders"] == 0
    assert performance["Blue Ridge Supplies"]["on_time_delivery_rate"] == pytest.approx(100.0)

    # Falcon has zero delivered orders - must not divide by zero.
    assert performance["Falcon Logistics"]["delivered_purchase_orders"] == 0
    assert performance["Falcon Logistics"]["on_time_delivery_rate"] == pytest.approx(0.0)


def test_procurement_spend_by_supplier_ranking():
    spend = fetch_procurement_spend_by_supplier()

    assert spend == [
        {"supplier_name": "Blue Ridge Supplies", "total_spend": pytest.approx(9000.0)},
        {"supplier_name": "Acme Robotics", "total_spend": pytest.approx(7000.0)},
        {"supplier_name": "Summit Materials", "total_spend": pytest.approx(6000.0)},
        {"supplier_name": "Falcon Logistics", "total_spend": pytest.approx(5000.0)},
        {"supplier_name": "Orion Parts", "total_spend": pytest.approx(4800.0)},
        {"supplier_name": "Nimbus Components", "total_spend": pytest.approx(3000.0)},
    ]
