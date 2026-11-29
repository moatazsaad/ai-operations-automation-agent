"""Integration tests for app/services/metrics_service.py against the
synthetic data in app/database/seed.sql.
"""

import pytest

from app.services.metrics_service import (
    fetch_average_order_value,
    fetch_top_customers,
    fetch_top_products,
    fetch_total_orders,
    fetch_total_revenue,
)


def test_total_revenue_last_7_days():
    assert fetch_total_revenue(days=7) == pytest.approx(4000.0)


def test_total_revenue_all_time():
    assert fetch_total_revenue(days=None) == pytest.approx(5500.0)


def test_total_orders_last_7_days():
    assert fetch_total_orders(days=7) == 6


def test_total_orders_all_time():
    assert fetch_total_orders(days=None) == 8


def test_average_order_value_last_7_days():
    assert fetch_average_order_value(days=7) == pytest.approx(4000.0 / 6)


def test_top_customers_last_7_days():
    customers = fetch_top_customers(limit=3, days=7)

    assert [c["customer_name"] for c in customers] == [
        "Initech Supply",
        "Globex Manufacturing",
        "Stark Industrial",
    ]
    assert customers[0]["total_spent"] == pytest.approx(1250.0)
    assert customers[1]["total_spent"] == pytest.approx(1200.0)


def test_top_products_last_7_days():
    products = fetch_top_products(limit=3, days=7)

    assert [p["product_name"] for p in products] == ["Widget A", "Widget B", "Gadget X"]
    assert products[0]["product_revenue"] == pytest.approx(1750.0)


def test_total_revenue_rejects_negative_days():
    with pytest.raises(ValueError):
        fetch_total_revenue(days=-1)


def test_top_customers_rejects_out_of_range_limit():
    with pytest.raises(ValueError):
        fetch_top_customers(limit=0)
    with pytest.raises(ValueError):
        fetch_top_customers(limit=21)
