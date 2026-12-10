"""The standalone MCP server (procurement-mcp/) must return the same numbers as
the demo's PostgreSQL service layer on the same synthetic data.

Needs DATABASE_URL (PostgreSQL) and `pip install -e procurement-mcp`.
"""

import os
from datetime import date

import pytest

pytestmark = pytest.mark.skipif(
    not os.getenv("DATABASE_URL"), reason="DATABASE_URL not set (needs PostgreSQL)"
)

standalone = pytest.importorskip("procurement_mcp.queries")


@pytest.fixture(scope="module")
def both(restore_fixture_data):
    from app.database.seed_synthetic import seed
    from app.services import procurement_metrics_service as pg
    from procurement_mcp.data import load_synthetic

    today = date.today()
    seed(today=today)
    return pg, load_synthetic(today), today


def test_late_purchase_orders_match(both):
    pg, ds, today = both
    a = {(p["supplier_name"], p["item_name"], p["expected_delivery_date"])
         for p in pg.fetch_delayed_purchase_orders()}
    b = {(p["supplier_name"], p["item_name"], p["expected_delivery_date"])
         for p in standalone.delayed_purchase_orders(ds.conn, today)}
    assert a and a == b


def test_supplier_delay_ranking_matches(both):
    pg, ds, today = both
    a = sorted(pg.fetch_top_delayed_suppliers(limit=100), key=lambda s: s["supplier_name"])
    b = sorted(standalone.top_delayed_suppliers(ds.conn, today, limit=100), key=lambda s: s["supplier_name"])
    assert [s["supplier_name"] for s in a] == [s["supplier_name"] for s in b]
    for x, y in zip(a, b):
        assert x["delayed_po_count"] == y["delayed_po_count"]
        assert x["max_days_delayed"] == y["max_days_delayed"]
        assert x["average_days_delayed"] == pytest.approx(y["average_days_delayed"], abs=0.01)


def test_supplier_performance_matches(both):
    pg, ds, today = both
    a = {s["supplier_name"]: s for s in pg.fetch_supplier_performance()}
    b = {s["supplier_name"]: s for s in standalone.supplier_performance(ds.conn, today)}
    # The demo also lists suppliers with no POs; the standalone server only knows suppliers from POs.
    a = {k: v for k, v in a.items() if v["total_purchase_orders"]}
    assert a.keys() == b.keys()
    for name, x in a.items():
        y = b[name]
        for field in ("total_purchase_orders", "delayed_purchase_orders",
                      "delivered_purchase_orders", "on_time_deliveries"):
            assert x[field] == y[field], (name, field)
        assert x["on_time_delivery_rate"] == pytest.approx(y["on_time_delivery_rate"], abs=0.01)
        assert x["total_spend"] == pytest.approx(y["total_spend"], abs=0.01)


def test_spend_matches(both):
    pg, ds, _ = both
    a = {s["supplier_name"]: s["total_spend"] for s in pg.fetch_procurement_spend_by_supplier()}
    b = {s["supplier_name"]: s["total_spend"] for s in standalone.spend_by_supplier(ds.conn)}
    assert a.keys() == b.keys()
    for name in a:
        assert a[name] == pytest.approx(b[name], abs=0.01)


def _without_data_quality(rows):
    # The service layer flags NULL columns in `data_quality_issues`; the
    # standalone server has no such field. Synthetic data has no gaps, so
    # the list must be empty, and the remaining fields must match exactly.
    for row in rows:
        assert row.pop("data_quality_issues", []) == []
    return rows


def test_stock_and_reorder_match(both):
    pg, ds, _ = both
    key = lambda r: r["item_name"]
    assert (sorted(_without_data_quality(pg.fetch_low_stock_items()), key=key)
            == sorted(standalone.low_stock_items(ds.conn), key=key))
    assert (sorted(_without_data_quality(pg.fetch_reorder_recommendations()), key=key)
            == sorted(standalone.reorder_recommendations(ds.conn), key=key))
