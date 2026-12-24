"""Deterministic risk detection and prioritization.

This is the part of the risk review that must never be left to a model:
what counts as a risk, how severe it is, and what order the risks come in.
Everything here is plain SQL plus plain Python rules, so the same data
always yields the same register, and any entry in an old audit record can
be re-derived by hand.

Structure:
  load_snapshot()      - the only function that touches the database
  detect_risks(snap)   - pure: snapshot -> unordered risks
  prioritize(risks)    - pure: risks -> total order
  build_risk_register()- load + detect + prioritize, the public entry point

Keeping detection pure means the tests can feed it shapes the seed data
doesn't contain (an on-schedule inbound PO, an isolated overdue PO)
without writing to the database.

Known limitation: inventory and purchase orders are joined on the
`item_name` text column - the schema has no item master table. Seed data
uses consistent names; real data would need an items table.

Missing data: the configured database predates schema.sql and allows NULL
safety stock and NULL expected delivery dates, which schema.sql forbids.
A missing value is never replaced by a guess. It stays None, the rules
treat it as unknown (an undated PO is neither late nor on schedule), and
the risk lists it in `data_quality_issues` (appendix B 4.13).
"""

from app.database.db import get_connection
from app.services.procurement_metrics_service import fetch_supplier_performance

# Every threshold the rules use, in one place. These are judgment calls,
# not facts - tune them here, and the tests that pin seed-data outcomes
# will tell you what moved.
RISK_THRESHOLDS = {
    # A supplier whose delivered POs arrive on time less often than this
    # is flagged. Needs at least one delivery: a supplier with no delivery
    # history has no rate (fetch_supplier_performance reports 0.0 for it,
    # which would be a false signal).
    "supplier_on_time_rate_min": 70.0,
    # Supplier reliability risks escalate from medium to high above this
    # share of total procurement spend.
    "supplier_spend_share_high": 15.0,
    # An open PO this many days past due is a risk on its own, even for an
    # item whose stock is healthy.
    "po_overdue_days": 14,
    # Minimum on-time rate for a supplier to be suggested as a source for
    # an item it has delivered before.
    "qualified_supplier_on_time_min": 70.0,
}

SEVERITY_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3}

INVENTORY_DELAYED_INBOUND = "inventory_delayed_inbound"
INVENTORY_NO_INBOUND = "inventory_no_inbound"
INVENTORY_INBOUND_ON_SCHEDULE = "inventory_inbound_on_schedule"
# Open inbound PO(s), none late, but at least one has no expected delivery
# date - so "on schedule" can't be claimed.
INVENTORY_INBOUND_UNSCHEDULED = "inventory_inbound_unscheduled"
SUPPLIER_UNRELIABLE = "supplier_unreliable"
PO_CRITICALLY_OVERDUE = "po_critically_overdue"

INVENTORY_RISK_TYPES = {
    INVENTORY_DELAYED_INBOUND,
    INVENTORY_NO_INBOUND,
    INVENTORY_INBOUND_ON_SCHEDULE,
    INVENTORY_INBOUND_UNSCHEDULED,
}

STOCKOUT = "stockout"
LOW_STOCK = "low_stock"


# --- Database access ---------------------------------------------------------


def load_snapshot() -> dict:
    """Read everything the rules need, in one connection.

    Returns plain dicts and lists so detect_risks() never needs a database.
    """
    conn = get_connection()
    cursor = conn.cursor()

    try:
        # Items at or below reorder point - same predicate as
        # fetch_low_stock_items(), so the register and the dashboard agree.
        cursor.execute(
            """
            SELECT item_name, category, current_stock, reorder_point, safety_stock
            FROM inventory
            WHERE current_stock <= reorder_point
            ORDER BY item_name
            """
        )
        inventory = [
            {
                "item_name": row[0],
                "category": row[1],
                "current_stock": int(row[2]),
                "reorder_point": int(row[3]),
                "safety_stock": _int_or_none(row[4]),
            }
            for row in cursor.fetchall()
        ]

        # Every PO not yet delivered. "Delayed" uses the same rule as
        # fetch_delayed_purchase_orders(): no delivery and past due.
        cursor.execute(
            """
            SELECT po.id, s.name, po.item_name, po.expected_delivery_date,
                   po.total_amount,
                   (po.expected_delivery_date < CURRENT_DATE) AS is_delayed,
                   GREATEST(CURRENT_DATE - po.expected_delivery_date, 0) AS days_late
            FROM purchase_orders po
            JOIN suppliers s ON s.id = po.supplier_id
            WHERE po.actual_delivery_date IS NULL
            ORDER BY po.id
            """
        )
        # A PO with no expected date gets is_delayed/days_late None, not
        # False/0: "not late" would be a guess. (GREATEST ignores NULLs, so
        # the SQL alone would have said 0 days late.)
        open_purchase_orders = [
            {
                "purchase_order_id": int(row[0]),
                "supplier_name": row[1],
                "item_name": row[2],
                "expected_delivery_date": str(row[3]) if row[3] is not None else None,
                "total_amount": float(row[4]),
                "is_delayed": bool(row[5]) if row[3] is not None else None,
                "days_late": int(row[6]) if row[3] is not None else None,
            }
            for row in cursor.fetchall()
        ]

        # Which suppliers have actually delivered which items - the
        # evidence that a supplier can be a source for an item.
        cursor.execute(
            """
            SELECT DISTINCT po.item_name, s.name
            FROM purchase_orders po
            JOIN suppliers s ON s.id = po.supplier_id
            WHERE po.actual_delivery_date IS NOT NULL
            ORDER BY po.item_name, s.name
            """
        )
        delivered_pairs = [(row[0], row[1]) for row in cursor.fetchall()]
    finally:
        cursor.close()
        conn.close()

    # This dashboard query opens its own connection. Supplier data may
    # have changed since we read the inventory and orders above.
    suppliers = fetch_supplier_performance()

    return {
        "inventory": inventory,
        "open_purchase_orders": open_purchase_orders,
        "delivered_pairs": delivered_pairs,
        "suppliers": suppliers,
    }


# --- Pure helpers --------------------------------------------------------------


def _int_or_none(value) -> int | None:
    return None if value is None else int(value)


def recommended_order_quantity(item: dict) -> int | None:
    """Same formula as fetch_reorder_recommendations(): back up to
    reorder point plus safety stock. None when safety stock is missing -
    the quantity can't be computed, and is never guessed."""
    # Missing safety stock means we cannot calculate a reliable quantity.
    if item["safety_stock"] is None:
        return None
    # For Steel Brackets in the test data, 20 + 10 - 5 gives 25 units.
    return item["reorder_point"] + item["safety_stock"] - item["current_stock"]


def dated_deliveries(stats: dict) -> int:
    """Delivered POs that had an expected date - the only ones an on-time
    rate can be measured on."""
    return stats["delivered_purchase_orders"] - stats["deliveries_without_due_date"]


def inventory_status(item: dict) -> str:
    return STOCKOUT if item["current_stock"] == 0 else LOW_STOCK


def _supplier_index(snapshot: dict) -> dict:
    return {row["supplier_name"]: row for row in snapshot["suppliers"]}


def _spend_shares(snapshot: dict) -> dict:
    total = sum(row["total_spend"] for row in snapshot["suppliers"])
    if total <= 0:
        return {row["supplier_name"]: 0.0 for row in snapshot["suppliers"]}
    return {row["supplier_name"]: round(row["total_spend"] / total * 100, 1) for row in snapshot["suppliers"]}


def qualified_suppliers(snapshot: dict, item_name: str) -> list[str]:
    """Suppliers the code would accept as a source for this item.

    A supplier qualifies only if it has delivered this item before, has no
    currently delayed PO for it, and meets the on-time threshold. The
    alternative-supplier action validator uses this same function, so the
    model can only ever pick from this list.
    """
    suppliers = _supplier_index(snapshot)
    delayed_for_item = {
        po["supplier_name"]
        for po in snapshot["open_purchase_orders"]
        if po["item_name"] == item_name and po["is_delayed"]
    }
    delivered_by = {supplier for item, supplier in snapshot["delivered_pairs"] if item == item_name}

    result = []
    # Try suppliers that delivered this item before and have no late order for it.
    for name in sorted(delivered_by - delayed_for_item):
        stats = suppliers.get(name)
        if stats is None or dated_deliveries(stats) == 0:
            continue
        if stats["on_time_delivery_rate"] >= RISK_THRESHOLDS["qualified_supplier_on_time_min"]:
            result.append(name)
    return result


# --- Rules -------------------------------------------------------------------------


def _inventory_risk(snapshot: dict, item: dict) -> dict:
    name = item["item_name"]
    status = inventory_status(item)
    # Start with this item alone so a late order for a different part cannot raise its risk.
    open_pos = [po for po in snapshot["open_purchase_orders"] if po["item_name"] == name]
    delayed = [po for po in open_pos if po["is_delayed"]]
    # Without a due date we cannot say whether a delivery is late.
    undated = [po for po in open_pos if po["is_delayed"] is None]
    qualified = qualified_suppliers(snapshot, name)
    quantity = recommended_order_quantity(item)
    prefix = "Stockout" if status == STOCKOUT else "Low stock"

    issues = []
    if item["safety_stock"] is None:
        issues.append(f"Safety stock is missing for {name}, so the recommended order quantity can't be computed.")
    for po in undated:
        issues.append(
            f"PO #{po['purchase_order_id']} from {po['supplier_name']} has no expected delivery date, "
            f"so whether it is late is unknown."
        )

    if delayed:
        risk_type = INVENTORY_DELAYED_INBOUND
        implicated = delayed
        # Count the dollars tied up in late orders. This is an exposure estimate.
        value = round(sum(po["total_amount"] for po in delayed), 2)
        basis = "Value of the delayed inbound purchase orders for this item."
        urgency = max(po["days_late"] for po in delayed)
        sole_source = not qualified
        # Running out or having no qualified backup makes this delay critical.
        if status == STOCKOUT or sole_source:
            severity = "critical"
        else:
            severity = "high"
        late = (
            f"inbound PO {urgency} days late"
            if len(delayed) == 1
            else f"{len(delayed)} inbound POs late (max {urgency} days)"
        )
        title = f"{prefix}: {name} - {late}" + (", no alternative supplier" if sole_source else "")
    elif undated:
        risk_type = INVENTORY_INBOUND_UNSCHEDULED
        implicated = open_pos
        value = round(sum(po["total_amount"] for po in open_pos), 2)
        basis = "Value of the open inbound purchase orders; at least one has no expected delivery date."
        urgency = 0
        # Unknown is not on schedule: one step above the on-schedule tier.
        severity = "high" if status == STOCKOUT else "medium"
        title = f"{prefix}: {name} - inbound PO has no expected delivery date"
    elif open_pos:
        risk_type = INVENTORY_INBOUND_ON_SCHEDULE
        implicated = open_pos
        value = round(sum(po["total_amount"] for po in open_pos), 2)
        basis = "Value of the open inbound purchase orders, none yet past due."
        urgency = 0
        severity = "high" if status == STOCKOUT else "low"
        title = f"{prefix}: {name} - inbound PO not yet due"
    else:
        risk_type = INVENTORY_NO_INBOUND
        implicated = []
        value = 0.0
        basis = "No open purchase order to value; the schema has no unit cost to estimate the shortfall."
        urgency = 0
        if status == STOCKOUT:
            severity = "critical"
        # A shortfall that can't be sized isn't downgraded to medium.
        elif quantity is None or quantity >= item["reorder_point"]:
            severity = "high"
        else:
            severity = "medium"
        title = f"{prefix}: {name} - no inbound purchase order"

    on_hand = "0 on hand" if status == STOCKOUT else f"{item['current_stock']} on hand"
    stock_terms = (
        "safety stock missing; recommended order quantity unknown"
        if quantity is None
        else f"safety stock {item['safety_stock']}; recommended order quantity {quantity}"
    )
    category = f" ({item['category']})" if item["category"] else ""
    summary = f"{name}{category}: {on_hand}, reorder point {item['reorder_point']}, {stock_terms}."

    return {
        "risk_key": f"{risk_type}:{name}",
        "risk_type": risk_type,
        "severity": severity,
        "title": title,
        "summary": summary,
        "item_name": name,
        "inventory_status": status,
        "current_stock": item["current_stock"],
        "reorder_point": item["reorder_point"],
        "safety_stock": item["safety_stock"],
        "recommended_order_quantity": quantity,
        "supplier_names": sorted({po["supplier_name"] for po in implicated}),
        "purchase_order_ids": [po["purchase_order_id"] for po in implicated],
        "qualified_suppliers": qualified,
        "value_at_risk": value,
        "value_at_risk_basis": basis,
        "urgency_days": urgency,
        "supplier_on_time_rate": None,
        "supplier_spend_share": None,
        "data_quality_issues": issues,
    }


def _supplier_risks(snapshot: dict) -> list[dict]:
    shares = _spend_shares(snapshot)
    risks = []
    for row in snapshot["suppliers"]:
        name = row["supplier_name"]
        # No dated delivery means no rate (it reads 0.0), not a bad one.
        if dated_deliveries(row) == 0:
            continue
        rate = row["on_time_delivery_rate"]
        if rate >= RISK_THRESHOLDS["supplier_on_time_rate_min"]:
            continue

        share = shares.get(name, 0.0)
        delayed = [
            po for po in snapshot["open_purchase_orders"] if po["supplier_name"] == name and po["is_delayed"]
        ]
        undated = row["deliveries_without_due_date"]
        issues = (
            [f"{undated} delivered PO(s) from {name} have no expected delivery date and are left out of the on-time rate."]
            if undated
            else []
        )
        risks.append(
            {
                "risk_key": f"{SUPPLIER_UNRELIABLE}:{name}",
                "risk_type": SUPPLIER_UNRELIABLE,
                "severity": "high" if share >= RISK_THRESHOLDS["supplier_spend_share_high"] else "medium",
                "title": f"Supplier reliability: {name} - {rate:.1f}% on-time, {share:.1f}% of spend",
                "summary": (
                    f"{name}: {row['on_time_deliveries']} of {dated_deliveries(row)} delivered "
                    f"POs on time; {len(delayed)} currently delayed; ${row['total_spend']:,.2f} total spend."
                ),
                "item_name": None,
                "inventory_status": None,
                "current_stock": None,
                "reorder_point": None,
                "safety_stock": None,
                "recommended_order_quantity": None,
                "supplier_names": [name],
                "purchase_order_ids": [po["purchase_order_id"] for po in delayed],
                "qualified_suppliers": [],
                "value_at_risk": round(row["total_spend"] * (1 - rate / 100), 2),
                "value_at_risk_basis": "Total spend with this supplier weighted by its late-delivery rate.",
                "urgency_days": max((po["days_late"] for po in delayed), default=0),
                "supplier_on_time_rate": rate,
                "supplier_spend_share": share,
                "data_quality_issues": issues,
            }
        )
    return risks


def _overdue_po_risks(snapshot: dict, already_covered: set[int]) -> list[dict]:
    risks = []
    for po in snapshot["open_purchase_orders"]:
        if not po["is_delayed"] or po["days_late"] <= RISK_THRESHOLDS["po_overdue_days"]:
            continue
        # A PO already explained by an inventory risk would be the same
        # problem listed twice.
        if po["purchase_order_id"] in already_covered:
            continue
        risks.append(
            {
                "risk_key": f"{PO_CRITICALLY_OVERDUE}:PO-{po['purchase_order_id']}",
                "risk_type": PO_CRITICALLY_OVERDUE,
                "severity": "high",
                "title": (
                    f"Overdue PO #{po['purchase_order_id']}: {po['item_name']} from "
                    f"{po['supplier_name']} - {po['days_late']} days late"
                ),
                "summary": (
                    f"PO #{po['purchase_order_id']} for {po['item_name']} was due "
                    f"{po['expected_delivery_date']} and has not been delivered."
                ),
                "item_name": po["item_name"],
                "inventory_status": None,
                "current_stock": None,
                "reorder_point": None,
                "safety_stock": None,
                "recommended_order_quantity": None,
                "supplier_names": [po["supplier_name"]],
                "purchase_order_ids": [po["purchase_order_id"]],
                "qualified_suppliers": [],
                "value_at_risk": round(po["total_amount"], 2),
                "value_at_risk_basis": "Value of the overdue purchase order.",
                "urgency_days": po["days_late"],
                "supplier_on_time_rate": None,
                "supplier_spend_share": None,
                "data_quality_issues": [],
            }
        )
    return risks


def detect_risks(snapshot: dict) -> list[dict]:
    """Apply every rule to a snapshot. Unordered; see prioritize()."""
    inventory_risks = [_inventory_risk(snapshot, item) for item in snapshot["inventory"]]
    # Skip a separate overdue alert for any PO already covered by an inventory risk.
    covered = {po_id for risk in inventory_risks for po_id in risk["purchase_order_ids"]}
    return inventory_risks + _supplier_risks(snapshot) + _overdue_po_risks(snapshot, covered)


def prioritize(risks: list[dict]) -> list[dict]:
    """Total, deterministic order - deliberately not a weighted score.

    Severity first; within a tier an actual stockout comes before low
    stock (it is already stopping work); then exposure, then urgency; the
    risk_key breaks any remaining tie so the order never depends on
    query order.
    """
    return sorted(
        risks,
        key=lambda r: (
            SEVERITY_RANK[r["severity"]],
            0 if r["inventory_status"] == STOCKOUT else 1,
            # Negative values put the largest dollar amounts first in an ascending sort.
            -r["value_at_risk"],
            -r["urgency_days"],
            r["risk_key"],
        ),
    )


def build_risk_register() -> list[dict]:
    """The prioritized risk register for the current data."""
    return prioritize(detect_risks(load_snapshot()))


def fetch_item_supply_chain(item_name: str) -> dict:
    """Everything known about one item's supply: its inventory position,
    every purchase order for it, and which suppliers qualify as a source.

    The investigation tool behind the MCP tool get_item_supply_chain. Works
    for any item, not only risky ones. An unknown item returns
    {"found": False} rather than raising, so the model gets a usable answer.
    """
    item_name = (item_name or "").strip()[:200]
    conn = get_connection()
    cursor = conn.cursor()

    try:
        cursor.execute(
            """
            SELECT item_name, category, current_stock, reorder_point, safety_stock
            FROM inventory
            WHERE item_name = %s
            """,
            (item_name,),
        )
        inventory_row = cursor.fetchone()

        cursor.execute(
            """
            SELECT po.id, s.name, po.expected_delivery_date, po.actual_delivery_date, po.total_amount,
                   CASE
                       WHEN po.expected_delivery_date IS NULL AND po.actual_delivery_date IS NULL THEN 'open_no_due_date'
                       WHEN po.expected_delivery_date IS NULL THEN 'delivered_no_due_date'
                       WHEN po.actual_delivery_date IS NULL AND po.expected_delivery_date < CURRENT_DATE THEN 'delayed'
                       WHEN po.actual_delivery_date IS NULL THEN 'open'
                       WHEN po.actual_delivery_date <= po.expected_delivery_date THEN 'delivered_on_time'
                       ELSE 'delivered_late'
                   END AS delivery_status
            FROM purchase_orders po
            JOIN suppliers s ON s.id = po.supplier_id
            WHERE po.item_name = %s
            ORDER BY po.id
            """,
            (item_name,),
        )
        po_rows = cursor.fetchall()
    finally:
        cursor.close()
        conn.close()

    if inventory_row is None and not po_rows:
        return {"found": False, "item_name": item_name}

    inventory = None
    issues = []
    if inventory_row is not None:
        item = {
            "item_name": inventory_row[0],
            "category": inventory_row[1],
            "current_stock": int(inventory_row[2]),
            "reorder_point": int(inventory_row[3]),
            "safety_stock": _int_or_none(inventory_row[4]),
        }
        below = item["current_stock"] <= item["reorder_point"]
        inventory = {
            **item,
            "inventory_status": inventory_status(item) if below else "healthy",
            "recommended_order_quantity": recommended_order_quantity(item) if below else 0,
        }
        if item["safety_stock"] is None:
            issues.append("Safety stock is missing, so a recommended order quantity can't be computed.")
    issues += [
        f"PO #{int(row[0])} has no expected delivery date." for row in po_rows if row[2] is None
    ]

    return {
        "found": True,
        "item_name": item_name,
        "inventory": inventory,
        "purchase_orders": [
            {
                "purchase_order_id": int(row[0]),
                "supplier_name": row[1],
                "expected_delivery_date": str(row[2]) if row[2] is not None else None,
                "actual_delivery_date": str(row[3]) if row[3] is not None else None,
                "total_amount": float(row[4]),
                "delivery_status": row[5],
            }
            for row in po_rows
        ],
        "qualified_suppliers": qualified_suppliers(load_snapshot(), item_name),
        "data_quality_issues": issues,
    }
