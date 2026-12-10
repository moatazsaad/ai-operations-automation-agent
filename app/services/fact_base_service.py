"""The fact base: everything true about the current data, tied to entities.

The claim checker (claim_check_service) verifies a figure against the
supplier, item or PO the sentence is about, so it needs facts keyed by
entity, not a bag of numbers. Two callers use it:

- the risk review, to warn approvers about figures in model text that the
  data doesn't support (ch 17), and
- the eval harness, which captures it once per scenario and stores it with
  the run, so a recorded run is re-scored against the data it ran on
  (ch 18).

It is computed from the raw rows with its own SQL and Python, deliberately
NOT through the metric or risk services. If one of those had a bug,
reusing it here would make the check agree with the bug. The definitions
match the rules in chapters 2-3 (delayed = no delivery and past due;
on-time rate over dated deliveries only); tests/test_eval_scorers.py pins
them to seed.sql. The cost is a second implementation that can drift
(appendix B 6.15).
"""

from datetime import date

from app.database.db import get_connection


def build_fact_base() -> dict:
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT CURRENT_DATE")
            today = cursor.fetchone()[0]
            cursor.execute("SELECT name FROM suppliers ORDER BY id")
            supplier_names = [row[0] for row in cursor.fetchall()]
            cursor.execute(
                """SELECT po.id, s.name, po.item_name, po.expected_delivery_date, po.actual_delivery_date,
                          po.total_amount
                   FROM purchase_orders po LEFT JOIN suppliers s ON s.id = po.supplier_id ORDER BY po.id"""
            )
            po_rows = cursor.fetchall()
            cursor.execute("SELECT item_name, category, current_stock, reorder_point, safety_stock FROM inventory")
            inventory_rows = cursor.fetchall()
            cursor.execute(
                """SELECT o.total_amount, o.status, o.order_date, c.name, p.name
                   FROM orders o JOIN customers c ON c.id = o.customer_id JOIN products p ON p.id = o.product_id"""
            )
            order_rows = cursor.fetchall()
    finally:
        conn.close()

    pos = {str(row[0]): _po(row, today) for row in po_rows}
    suppliers = {name: _supplier(name, pos) for name in supplier_names}
    total_spend = round(sum(s["spend"] for s in suppliers.values()), 2)
    for s in suppliers.values():
        s["spend_share"] = round(s["spend"] / total_spend * 100, 1) if total_spend else None
    items = {row[0]: _item(row, pos) for row in inventory_rows}
    for po in pos.values():  # PO items with no inventory row are still entities
        items.setdefault(po["item"], _item((po["item"], None, None, None, None), pos))

    return {
        "today": today.isoformat(),
        "pos": pos,
        "suppliers": suppliers,
        "items": items,
        "totals": {
            "total_spend": total_spend,
            "purchase_orders": len(pos),
            "delayed_purchase_orders": sum(1 for p in pos.values() if p["status"] == "delayed"),
            "suppliers": len(suppliers),
            "low_stock_items": sum(1 for i in items.values() if i["low"]),
        },
        "sales": _sales(order_rows, today),
    }


def _po(row, today: date) -> dict:
    po_id, supplier, item, expected, actual, amount = row
    if expected is None:
        status = "open_undated" if actual is None else "delivered_undated"
        days_late = None
    elif actual is None:
        status = "delayed" if expected < today else "open"
        days_late = (today - expected).days if expected < today else 0
    elif actual <= expected:
        status, days_late = "delivered_on_time", 0
    else:
        status, days_late = "delivered_late", (actual - expected).days
    return {
        "id": int(po_id), "supplier": supplier, "item": item, "amount": float(amount), "status": status,
        "expected": expected.isoformat() if expected else None, "actual": actual.isoformat() if actual else None,
        "days_late": days_late,
        "days_until_due": (expected - today).days if status == "open" else None,
    }


def _supplier(name: str, pos: dict) -> dict:
    own = [p for p in pos.values() if p["supplier"] == name]
    by = lambda *statuses: [p for p in own if p["status"] in statuses]  # noqa: E731
    delayed = by("delayed")
    delivered = by("delivered_on_time", "delivered_late", "delivered_undated")
    dated = by("delivered_on_time", "delivered_late")
    on_time = by("delivered_on_time")
    return {
        "total_pos": len(own),
        "delayed": len(delayed),
        "delivered": len(delivered),
        "on_time": len(on_time),
        "late_deliveries": len(by("delivered_late")),
        "open_not_due": len(by("open")),
        "open_total": len(by("open", "delayed", "open_undated")),
        "spend": round(sum(p["amount"] for p in own), 2),
        "delayed_amount": round(sum(p["amount"] for p in delayed), 2),
        "on_time_rate": round(len(on_time) / len(dated) * 100, 2) if dated else None,
        "max_days_late": max((p["days_late"] for p in delayed), default=None),
        "avg_days_late": round(sum(p["days_late"] for p in delayed) / len(delayed), 2) if delayed else None,
        "po_ids": [p["id"] for p in own],
        "delayed_po_ids": [p["id"] for p in delayed],
        "items": sorted({p["item"] for p in own}),
    }


def _item(row, pos: dict) -> dict:
    name, category, stock, reorder_point, safety_stock = row
    own = [p for p in pos.values() if p["item"] == name]
    delayed = [p for p in own if p["status"] == "delayed"]
    open_ = [p for p in own if p["status"] in {"open", "delayed", "open_undated"}]
    known = stock is not None and reorder_point is not None
    return {
        "category": category,
        "current_stock": stock,
        "reorder_point": reorder_point,
        "safety_stock": safety_stock,
        "recommended_quantity": (reorder_point + safety_stock - stock) if known and safety_stock is not None else None,
        "shortfall": (reorder_point - stock) if known else None,
        "low": bool(known and stock <= reorder_point),
        "po_ids": [p["id"] for p in own],
        "delayed_po_ids": [p["id"] for p in delayed],
        "open_po_ids": [p["id"] for p in open_],
        "suppliers": sorted({p["supplier"] for p in own if p["supplier"]}),
        "delayed_amount": round(sum(p["amount"] for p in delayed), 2),
        "open_amount": round(sum(p["amount"] for p in open_), 2),
        "max_days_late": max((p["days_late"] for p in delayed), default=None),
    }


def _sales(rows, today: date) -> dict:
    # Same windows as the sales tools: completed orders, order_date >= today - N.
    completed = [(float(a), d, c, p) for a, status, d, c, p in rows if status == "completed"]
    out = {}
    for label, days in (("all", None), ("7d", 7), ("30d", 30)):
        chosen = [r for r in completed if days is None or (today - r[1]).days <= days]
        revenue = round(sum(r[0] for r in chosen), 2)
        customers: dict[str, float] = {}
        products: dict[str, float] = {}
        for amount, _, customer, product in chosen:
            customers[customer] = round(customers.get(customer, 0) + amount, 2)
            products[product] = round(products.get(product, 0) + amount, 2)
        out[label] = {"revenue": revenue, "orders": len(chosen),
                      "average_order_value": round(revenue / len(chosen), 2) if chosen else 0.0,
                      "customers": customers, "products": products}
    return out
