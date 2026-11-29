"""The services against the looser table shape of the original database.

schema.sql forbids NULLs that the database this project was first built on
allows: safety stock, expected delivery date, supplier, category (appendix
B 4.13). Before this was handled, one NULL safety stock or expected date
made the risk register raise TypeError, and the reorder endpoint 500.

Each test runs against a throwaway schema inside ai_ops_test whose tables
mirror that original shape - nullable columns, varchar text, a generated
total_amount - filled with the synthetic rows below. The connection the
services open is pointed at it through search_path, so the seeded public
tables are never touched. Expected values come from reading these rows.
"""

import uuid
from urllib.parse import quote

import psycopg2
import pytest
from fastapi.testclient import TestClient

from app.database import db
from app.main import app
from app.services import action_service, procurement_metrics_service, risk_service
from tests.conftest import OPERATOR_PASSWORD, OPERATOR_USERNAME, _test_url

# The column shape of the original database (from a catalog-only
# comparison; no rows were read). Only the columns the services touch.
LEGACY_DDL = """
CREATE TABLE suppliers (
    id SERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL
);
CREATE TABLE purchase_orders (
    id SERIAL PRIMARY KEY,
    supplier_id INTEGER REFERENCES suppliers(id),
    item_name VARCHAR(255) NOT NULL,
    quantity INTEGER NOT NULL,
    unit_price NUMERIC(12, 2) NOT NULL,
    total_amount NUMERIC(12, 2) GENERATED ALWAYS AS (quantity * unit_price) STORED,
    order_date DATE NOT NULL,
    expected_delivery_date DATE,
    actual_delivery_date DATE,
    status VARCHAR(50) DEFAULT 'open'
);
CREATE TABLE inventory (
    id SERIAL PRIMARY KEY,
    item_name VARCHAR(255) NOT NULL,
    category VARCHAR(100),
    current_stock INTEGER NOT NULL,
    reorder_point INTEGER NOT NULL,
    safety_stock INTEGER DEFAULT 0
);
"""

# Synthetic rows. PO ids are insertion order, 1-6.
LEGACY_ROWS = """
INSERT INTO suppliers (name) VALUES ('Acme Robotics'), ('Summit Materials');
INSERT INTO purchase_orders (supplier_id, item_name, quantity, unit_price, order_date,
                             expected_delivery_date, actual_delivery_date) VALUES
  (1, 'Steel Brackets', 10, 10,  CURRENT_DATE - 30, CURRENT_DATE - 10, NULL),              -- 1 late, $100
  (2, 'Conveyor Belts', 2,  100, CURRENT_DATE - 20, NULL,              NULL),              -- 2 open, undated, $200
  (2, 'Steel Brackets', 5,  10,  CURRENT_DATE - 60, CURRENT_DATE - 40, CURRENT_DATE - 41), -- 3 on time
  (2, 'Steel Brackets', 5,  10,  CURRENT_DATE - 50, NULL,              CURRENT_DATE - 30), -- 4 delivered, undated
  (1, 'Steel Brackets', 5,  10,  CURRENT_DATE - 50, CURRENT_DATE - 45, CURRENT_DATE - 40), -- 5 delivered late
  (NULL, 'Steel Brackets', 1, 10, CURRENT_DATE - 5, CURRENT_DATE + 5,  NULL);              -- 6 no supplier
INSERT INTO inventory (item_name, category, current_stock, reorder_point, safety_stock) VALUES
  ('Steel Brackets', 'Hardware', 5, 20, 10),
  ('Conveyor Belts', NULL,       3, 10, 4),
  ('Hydraulic Hoses', 'Equipment', 2, 10, NULL),
  ('LED Modules', 'Electronics', 80, 20, NULL);
"""


@pytest.fixture
def legacy_db(monkeypatch):
    name = f"legacy_{uuid.uuid4().hex[:8]}"
    conn = psycopg2.connect(_test_url)
    conn.autocommit = True
    with conn.cursor() as cursor:
        cursor.execute(f'CREATE SCHEMA "{name}"')
        cursor.execute(f'SET search_path TO "{name}"')
        cursor.execute(LEGACY_DDL)
        cursor.execute(LEGACY_ROWS)
    separator = "&" if "?" in _test_url else "?"
    monkeypatch.setattr(db, "DATABASE_URL", f"{_test_url}{separator}options={quote(f'-csearch_path={name}')}")
    try:
        yield
    finally:
        with conn.cursor() as cursor:
            cursor.execute("SET search_path TO public")
            cursor.execute(f'DROP SCHEMA "{name}" CASCADE')
        conn.close()


def _by_key(register):
    return {risk["risk_key"]: risk for risk in register}


def test_register_builds_and_flags_every_missing_value(legacy_db):
    risks = _by_key(risk_service.build_risk_register())

    hoses = risks["inventory_no_inbound:Hydraulic Hoses"]
    assert hoses["safety_stock"] is None
    assert hoses["recommended_order_quantity"] is None
    assert hoses["severity"] == "high"
    assert hoses["data_quality_issues"] == [
        "Safety stock is missing for Hydraulic Hoses, so the recommended order quantity can't be computed."
    ]

    belts = risks["inventory_inbound_unscheduled:Conveyor Belts"]
    assert belts["purchase_order_ids"] == [2]
    assert belts["value_at_risk"] == pytest.approx(200.0)
    assert belts["summary"].startswith("Conveyor Belts: 3 on hand")  # NULL category left out, not "None"
    assert belts["data_quality_issues"] == [
        "PO #2 from Summit Materials has no expected delivery date, so whether it is late is unknown."
    ]

    brackets = risks["inventory_delayed_inbound:Steel Brackets"]
    assert brackets["purchase_order_ids"] == [1]
    assert brackets["data_quality_issues"] == []

    # Healthy item with no safety stock: not a risk.
    assert not [key for key in risks if "LED Modules" in key]


def test_undated_delivery_is_left_out_of_the_on_time_rate(legacy_db):
    performance = {row["supplier_name"]: row for row in procurement_metrics_service.fetch_supplier_performance()}

    # Summit: delivered #3 (on time) and #4 (no due date). Counting #4 as
    # late - what `actual <= NULL` did - gave 50% and flagged a supplier
    # with a perfect measurable record.
    summit = performance["Summit Materials"]
    assert summit["delivered_purchase_orders"] == 2
    assert summit["deliveries_without_due_date"] == 1
    assert summit["on_time_delivery_rate"] == 100.0
    assert "supplier_unreliable:Summit Materials" not in _by_key(risk_service.build_risk_register())

    acme = performance["Acme Robotics"]
    assert (acme["deliveries_without_due_date"], acme["on_time_delivery_rate"]) == (0, 0.0)


def test_reorder_recommendation_with_no_safety_stock_has_no_quantity(legacy_db):
    rows = {row["item_name"]: row for row in procurement_metrics_service.fetch_reorder_recommendations()}

    assert rows["Hydraulic Hoses"]["recommended_order_quantity"] is None
    assert rows["Hydraulic Hoses"]["data_quality_issues"] == [
        "Safety stock is missing, so the order quantity can't be computed."
    ]
    assert rows["Steel Brackets"]["recommended_order_quantity"] == 25
    assert rows["Steel Brackets"]["data_quality_issues"] == []


def test_data_quality_issues_list_every_gap(legacy_db):
    issues = [(row["issue"], row["reference"]) for row in procurement_metrics_service.fetch_data_quality_issues()]

    assert issues == [
        ("missing_safety_stock", "Hydraulic Hoses"),
        ("missing_safety_stock", "LED Modules"),
        ("missing_expected_delivery_date", "PO #2 (Conveyor Belts)"),
        ("missing_expected_delivery_date", "PO #4 (Steel Brackets)"),
        ("missing_supplier", "PO #6 (Steel Brackets)"),
    ]


def test_item_supply_chain_reports_undated_orders(legacy_db):
    chain = risk_service.fetch_item_supply_chain("Steel Brackets")
    statuses = {po["purchase_order_id"]: po["delivery_status"] for po in chain["purchase_orders"]}

    # Without the explicit cases, #4 read as delivered_late (actual <= NULL).
    assert statuses == {1: "delayed", 3: "delivered_on_time", 4: "delivered_no_due_date", 5: "delivered_late"}
    assert chain["data_quality_issues"] == ["PO #4 has no expected delivery date."]

    hoses = risk_service.fetch_item_supply_chain("Hydraulic Hoses")
    assert hoses["inventory"]["recommended_order_quantity"] is None
    belts = risk_service.fetch_item_supply_chain("Conveyor Belts")
    assert belts["purchase_orders"][0]["delivery_status"] == "open_no_due_date"
    assert belts["purchase_orders"][0]["expected_delivery_date"] is None


def test_requisition_is_rejected_when_quantity_cannot_be_computed(legacy_db):
    snapshot = risk_service.load_snapshot()
    risk = _by_key(risk_service.build_risk_register())["inventory_no_inbound:Hydraulic Hoses"]
    proposal = action_service.ProposedAction(
        action_type="raise_reorder_requisition",
        rationale="stock is low",
        params={"item_name": "Hydraulic Hoses", "quantity": 12, "justification": "low stock"},
    )

    with pytest.raises(action_service.ProposalRejected, match="Safety stock is missing"):
        action_service.validate_proposal(risk, proposal, snapshot)


@pytest.mark.parametrize(
    "path",
    [
        "/api/metrics/risk-register",
        "/api/metrics/reorder-recommendations",
        "/api/metrics/low-stock-items",
        "/api/metrics/supplier-performance",
        "/api/metrics/data-quality",
    ],
)
def test_endpoints_serve_missing_values_instead_of_500(legacy_db, path):
    client = TestClient(app)
    assert client.post("/auth/login", json={"username": OPERATOR_USERNAME, "password": OPERATOR_PASSWORD}).status_code == 200

    response = client.get(path)

    assert response.status_code == 200, response.text
    assert response.json()
