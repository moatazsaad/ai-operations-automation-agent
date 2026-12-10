"""Business rules behind each tool, checked on the synthetic data at a fixed date."""

from datetime import date

import pytest

from procurement_mcp import queries, synthetic
from procurement_mcp.data import build_database, load_synthetic

AS_OF = date(2026, 6, 15)


@pytest.fixture(scope="module")
def ds():
    return load_synthetic(AS_OF)


def test_synthetic_data_is_deterministic():
    assert synthetic.build(AS_OF) == synthetic.build(AS_OF)
    assert synthetic.build(AS_OF) != synthetic.build(AS_OF, seed=7)


def test_summary_counts(ds):
    s = queries.data_summary(ds.conn, AS_OF)
    assert s["purchase_orders"] == 300
    assert s["suppliers"] <= 20
    assert s["inventory_items"] == 20
    assert s["late_purchase_orders"] == len(queries.delayed_purchase_orders(ds.conn, AS_OF))


def test_delayed_pos_are_overdue_and_undelivered(ds):
    delayed = queries.delayed_purchase_orders(ds.conn, AS_OF)
    assert delayed, "synthetic data should contain late purchase orders"
    undelivered = {p["po_number"] for p in synthetic.build(AS_OF)[0] if not p["actual_delivery_date"]}
    for po in delayed:
        assert date.fromisoformat(po["expected_delivery_date"]) < AS_OF
        assert po["po_number"] in undelivered
        assert po["days_late"] == (AS_OF - date.fromisoformat(po["expected_delivery_date"])).days
    days = [po["days_late"] for po in delayed]
    assert days == sorted(days, reverse=True)


def test_lateness_moves_with_the_as_of_date(ds):
    # Same rows measured a year earlier, before any expected date: nothing is late yet.
    late_now = len(queries.delayed_purchase_orders(ds.conn, AS_OF))
    late_before = len(queries.delayed_purchase_orders(ds.conn, date(2025, 6, 15)))
    assert late_before == 0 < late_now


def test_top_delayed_suppliers_are_ranked_and_limited(ds):
    top = queries.top_delayed_suppliers(ds.conn, AS_OF, limit=5)
    assert 0 < len(top) <= 5
    keys = [(s["delayed_po_count"], s["max_days_delayed"]) for s in top]
    assert keys == sorted(keys, reverse=True)
    for s in top:
        assert s["max_days_delayed"] >= s["average_days_delayed"] > 0


def test_top_delayed_counts_match_the_late_po_list(ds):
    delayed = queries.delayed_purchase_orders(ds.conn, AS_OF)
    for s in queries.top_delayed_suppliers(ds.conn, AS_OF, limit=50):
        mine = [p for p in delayed if p["supplier_name"] == s["supplier_name"]]
        assert s["delayed_po_count"] == len(mine)
        assert s["max_days_delayed"] == max(p["days_late"] for p in mine)


def test_supplier_performance_counts_are_consistent(ds):
    perf = queries.supplier_performance(ds.conn, AS_OF)
    assert sum(s["total_purchase_orders"] for s in perf) == 300
    for s in perf:
        assert s["on_time_deliveries"] <= s["delivered_purchase_orders"]
        assert s["delayed_purchase_orders"] + s["delivered_purchase_orders"] <= s["total_purchase_orders"]
        assert 0 <= s["on_time_delivery_rate"] <= 100


def test_spend_by_supplier_adds_up_to_total_po_spend(ds):
    total = sum(p["amount"] for p in synthetic.build(AS_OF)[0])
    spend = queries.spend_by_supplier(ds.conn)
    assert sum(s["total_spend"] for s in spend) == pytest.approx(total, abs=0.05)
    amounts = [s["total_spend"] for s in spend]
    assert amounts == sorted(amounts, reverse=True)


def test_low_stock_items_are_at_or_below_reorder_point(ds):
    items = queries.low_stock_items(ds.conn)
    assert items, "synthetic data should contain low-stock items"
    expected = {i["item"] for i in synthetic.build(AS_OF)[1] if i["current_stock"] <= i["reorder_point"]}
    assert {i["item_name"] for i in items} == expected


def test_reorder_quantity_restores_stock(ds):
    recs = queries.reorder_recommendations(ds.conn)
    assert recs
    for r in recs:
        qty = r["recommended_order_quantity"]
        assert qty == r["reorder_point"] + r["safety_stock"] - r["current_stock"]
        assert r["current_stock"] + qty >= r["reorder_point"]


def test_on_time_rate_is_zero_when_nothing_delivered():
    ds = build_database(
        [{"po_number": "1", "supplier": "Only Supplier", "item": "Widget",
          "expected_delivery_date": "2026-01-10", "actual_delivery_date": "", "amount": "100"}],
        None, "test", AS_OF,
    )
    (s,) = queries.supplier_performance(ds.conn, AS_OF)
    assert s["delivered_purchase_orders"] == 0
    assert s["on_time_delivery_rate"] == 0.0
    assert s["delayed_purchase_orders"] == 1


def test_delivered_late_is_not_on_time():
    rows = [
        {"po_number": "1", "supplier": "S", "item": "A", "expected_delivery_date": "2026-01-10",
         "actual_delivery_date": "2026-01-10", "amount": "1"},   # on the day: on time
        {"po_number": "2", "supplier": "S", "item": "B", "expected_delivery_date": "2026-01-10",
         "actual_delivery_date": "2026-01-11", "amount": "1"},   # a day late
    ]
    (s,) = queries.supplier_performance(build_database(rows, None, "t", AS_OF).conn, AS_OF)
    assert (s["delivered_purchase_orders"], s["on_time_deliveries"], s["on_time_delivery_rate"]) == (2, 1, 50.0)
    assert s["delayed_purchase_orders"] == 0   # delivered late is not "late" any more
