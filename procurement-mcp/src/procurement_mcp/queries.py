"""The SQL behind every tool. These are the same business rules as the demo's
PostgreSQL service layer (`app/services/procurement_metrics_service.py`),
written for SQLite and measured against an explicit "as of" date.

Business rules:
- Late: not delivered and the expected delivery date is before the as-of date.
- On time: delivered on or before the expected date.
- Low stock: current stock at or below the reorder point.
- Reorder quantity: reorder point + safety stock - current stock.
"""

from __future__ import annotations

import sqlite3
from datetime import date

DAYS_LATE = "CAST(julianday(:as_of) - julianday(po.expected_delivery_date) AS INTEGER)"
IS_LATE = "po.actual_delivery_date IS NULL AND po.expected_delivery_date < :as_of"


def _rows(conn: sqlite3.Connection, sql: str, params: dict | None = None) -> list[sqlite3.Row]:
    conn.row_factory = sqlite3.Row
    return conn.execute(sql, params or {}).fetchall()


def delayed_purchase_orders(conn: sqlite3.Connection, as_of: date) -> list[dict]:
    rows = _rows(conn, f"""
        SELECT po.po_number, s.name AS supplier_name, po.item_name,
               po.expected_delivery_date, {DAYS_LATE} AS days_late, po.total_amount
        FROM purchase_orders po JOIN suppliers s ON po.supplier_id = s.id
        WHERE {IS_LATE}
        ORDER BY days_late DESC, po.po_number
    """, {"as_of": as_of.isoformat()})
    return [dict(r) for r in rows]


def top_delayed_suppliers(conn: sqlite3.Connection, as_of: date, limit: int = 5) -> list[dict]:
    rows = _rows(conn, f"""
        SELECT s.name AS supplier_name,
               COUNT(po.id) AS delayed_po_count,
               ROUND(AVG({DAYS_LATE}), 2) AS average_days_delayed,
               MAX({DAYS_LATE}) AS max_days_delayed
        FROM purchase_orders po JOIN suppliers s ON po.supplier_id = s.id
        WHERE {IS_LATE}
        GROUP BY s.name
        ORDER BY delayed_po_count DESC, max_days_delayed DESC, supplier_name
        LIMIT :limit
    """, {"as_of": as_of.isoformat(), "limit": max(1, int(limit))})
    return [dict(r) for r in rows]


def supplier_performance(conn: sqlite3.Connection, as_of: date) -> list[dict]:
    rows = _rows(conn, f"""
        SELECT s.name AS supplier_name,
               COUNT(po.id) AS total_purchase_orders,
               SUM(CASE WHEN {IS_LATE} THEN 1 ELSE 0 END) AS delayed_purchase_orders,
               SUM(CASE WHEN po.actual_delivery_date IS NOT NULL THEN 1 ELSE 0 END)
                   AS delivered_purchase_orders,
               SUM(CASE WHEN po.actual_delivery_date IS NOT NULL
                         AND po.actual_delivery_date <= po.expected_delivery_date
                        THEN 1 ELSE 0 END) AS on_time_deliveries,
               ROUND(COALESCE(SUM(po.total_amount), 0), 2) AS total_spend
        FROM suppliers s LEFT JOIN purchase_orders po ON s.id = po.supplier_id
        GROUP BY s.name
        ORDER BY delayed_purchase_orders DESC, total_spend DESC, supplier_name
    """, {"as_of": as_of.isoformat()})
    result = []
    for r in rows:
        d = dict(r)
        delivered = d["delivered_purchase_orders"] or 0
        # Rate over delivered orders only; 0 when nothing has been delivered yet.
        d["on_time_delivery_rate"] = round(d["on_time_deliveries"] / delivered * 100, 2) if delivered else 0.0
        result.append(d)
    return result


def spend_by_supplier(conn: sqlite3.Connection) -> list[dict]:
    rows = _rows(conn, """
        SELECT s.name AS supplier_name, ROUND(SUM(po.total_amount), 2) AS total_spend
        FROM purchase_orders po JOIN suppliers s ON po.supplier_id = s.id
        GROUP BY s.name
        ORDER BY total_spend DESC, supplier_name
    """)
    return [dict(r) for r in rows]


def low_stock_items(conn: sqlite3.Connection) -> list[dict]:
    rows = _rows(conn, """
        SELECT item_name, category, current_stock, reorder_point
        FROM inventory
        WHERE current_stock <= reorder_point
        ORDER BY current_stock - reorder_point, item_name
    """)
    return [dict(r) for r in rows]


def reorder_recommendations(conn: sqlite3.Connection) -> list[dict]:
    rows = _rows(conn, """
        SELECT item_name, category, current_stock, reorder_point, safety_stock,
               reorder_point + safety_stock - current_stock AS recommended_order_quantity
        FROM inventory
        WHERE current_stock <= reorder_point
        ORDER BY recommended_order_quantity DESC, item_name
    """)
    return [dict(r) for r in rows]


def data_summary(conn: sqlite3.Connection, as_of: date) -> dict:
    (pos, suppliers, first, last, spend, late) = conn.execute(f"""
        SELECT COUNT(*), COUNT(DISTINCT supplier_id), MIN(order_date), MAX(order_date),
               ROUND(COALESCE(SUM(total_amount), 0), 2),
               SUM(CASE WHEN {IS_LATE} THEN 1 ELSE 0 END)
        FROM purchase_orders po
    """, {"as_of": as_of.isoformat()}).fetchone()
    items = conn.execute("SELECT COUNT(*) FROM inventory").fetchone()[0]
    return {
        "as_of_date": as_of.isoformat(),
        "purchase_orders": pos,
        "suppliers": suppliers,
        "first_order_date": first,
        "last_order_date": last,
        "total_po_spend": spend,
        "late_purchase_orders": late or 0,
        "inventory_items": items,
    }
