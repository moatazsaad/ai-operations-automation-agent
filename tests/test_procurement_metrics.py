"""Tests for the SQL behind the agent's procurement and sales tools.

They need a PostgreSQL database in DATABASE_URL. The suite rebuilds the
schema and loads the synthetic dataset before running, so never point it
at a database whose data you want to keep. Without DATABASE_URL the tests
are skipped.
"""

import os
import random
from datetime import date

import pytest

pytestmark = pytest.mark.skipif(
    not os.getenv("DATABASE_URL"), reason="DATABASE_URL not set (needs PostgreSQL)"
)


@pytest.fixture(scope="module", autouse=True)
def seeded(restore_fixture_data):
    from app.database.seed_synthetic import seed
    return seed()


@pytest.fixture(scope="module")
def pm():
    from app.services import procurement_metrics_service
    return procurement_metrics_service


def test_seed_loads_twenty_suppliers(seeded):
    assert seeded["suppliers"] == 20
    assert seeded["purchase_orders"] == 300


def test_low_stock_items_are_at_or_below_reorder_point(pm):
    items = pm.fetch_low_stock_items()
    assert items, "synthetic data should contain low-stock items"
    for item in items:
        assert item["current_stock"] <= item["reorder_point"]


def test_reorder_quantity_brings_stock_back_above_reorder_point(pm):
    for rec in pm.fetch_reorder_recommendations():
        qty = rec["recommended_order_quantity"]
        assert qty == rec["reorder_point"] + rec["safety_stock"] - rec["current_stock"]
        assert rec["current_stock"] + qty >= rec["reorder_point"]


def test_delayed_pos_are_overdue_and_undelivered(pm):
    delayed = pm.fetch_delayed_purchase_orders()
    assert delayed, "synthetic data should contain late purchase orders"
    for po in delayed:
        assert date.fromisoformat(po["expected_delivery_date"]) < date.today()


def test_supplier_performance_counts_are_consistent(pm):
    perf = pm.fetch_supplier_performance()
    assert len(perf) == 20
    for s in perf:
        assert s["on_time_deliveries"] <= s["delivered_purchase_orders"]
        assert s["delayed_purchase_orders"] + s["delivered_purchase_orders"] <= s["total_purchase_orders"]
        assert 0 <= s["on_time_delivery_rate"] <= 100


def test_top_delayed_suppliers_are_ranked_and_limited(pm):
    top = pm.fetch_top_delayed_suppliers(limit=5)
    assert 0 < len(top) <= 5
    counts = [s["delayed_po_count"] for s in top]
    assert counts == sorted(counts, reverse=True)
    for s in top:
        assert s["max_days_delayed"] >= s["average_days_delayed"] > 0


def test_spend_by_supplier_matches_total_po_spend(pm):
    from app.database.db import get_connection
    spend = pm.fetch_procurement_spend_by_supplier()
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT SUM(total_amount) FROM purchase_orders")
            total = float(cur.fetchone()[0])
    finally:
        conn.close()
    assert sum(s["total_spend"] for s in spend) == pytest.approx(total, abs=0.01)


def test_sales_metrics_only_count_completed_orders():
    from app.database.db import get_connection
    from app.services import metrics_service
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM orders WHERE status = 'completed'")
            completed = cur.fetchone()[0]
    finally:
        conn.close()
    assert metrics_service.fetch_total_orders() == completed


def test_seed_is_deterministic():
    from app.database.seed_synthetic import build_rows
    today = date(2026, 1, 15)
    assert build_rows(random.Random(42), today) == build_rows(random.Random(42), today)
