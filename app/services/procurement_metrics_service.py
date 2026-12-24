# Import the database connection function from your database module
from app.database.db import get_connection


# Function to fetch inventory items where current stock is at or below reorder point
def fetch_low_stock_items() -> list:
    conn = get_connection()
    # The cursor sends SQL to PostgreSQL and reads the answer.
    cursor = conn.cursor()

    # Include items exactly at the reorder point. The buyer should see them today.
    query = """
        SELECT item_name, category, current_stock, reorder_point
        FROM inventory
        WHERE current_stock <= reorder_point
    """

    try:
        cursor.execute(query)
        rows = cursor.fetchall()
    finally:
        # Release the database resources even if the query fails.
        cursor.close()
        conn.close()

    # Match each position in the SELECT list to a name the dashboard understands.
    return [
        {
            "item_name": row[0],
            "category": row[1],
            "current_stock": row[2],
            "reorder_point": row[3],
        }
        for row in rows
    ]


# Function to fetch purchase orders that are automatically delayed
def fetch_delayed_purchase_orders() -> list:
    conn = get_connection()
    cursor = conn.cursor()

    query = """
        SELECT po.id,
               s.name,
               po.item_name,
               po.expected_delivery_date,
               po.status
        FROM purchase_orders po
        JOIN suppliers s
        ON po.supplier_id = s.id
        WHERE po.actual_delivery_date IS NULL
        AND po.expected_delivery_date < CURRENT_DATE
    """

    try:
        cursor.execute(query)
        rows = cursor.fetchall()
    finally:
        cursor.close()
        conn.close()

    return [
        {
            "purchase_order_id": row[0],
            "supplier_name": row[1],
            "item_name": row[2],
            "expected_delivery_date": str(row[3]),
            "status": "automatically_detected_delay",
        }
        for row in rows
    ]

# Function to get the top delayed suppliers with delay severity
def fetch_top_delayed_suppliers(limit: int = 5) -> list:
    # Open database connection
    conn = get_connection()

    # Create cursor to run SQL
    cursor = conn.cursor()

    # This query:
    # 1. Finds delayed purchase orders
    # 2. Groups them by supplier
    # 3. Counts how many delayed POs each supplier has
    # 4. Calculates average days delayed
    # 5. Calculates maximum days delayed
    # 6. Returns only the top suppliers
    query = """
        SELECT
            s.name AS supplier_name,
            COUNT(po.id) AS delayed_po_count,
            ROUND(AVG(CURRENT_DATE - po.expected_delivery_date), 2) AS average_days_delayed,
            MAX(CURRENT_DATE - po.expected_delivery_date) AS max_days_delayed
        FROM purchase_orders po
        JOIN suppliers s
        ON po.supplier_id = s.id
        WHERE po.actual_delivery_date IS NULL
        AND po.expected_delivery_date < CURRENT_DATE
        GROUP BY s.name
        ORDER BY delayed_po_count DESC, max_days_delayed DESC
        LIMIT %s
    """

    try:
        # Execute query with safe limit parameter
        cursor.execute(query, (limit,))

        # Fetch returned rows
        rows = cursor.fetchall()
    finally:
        # Close database resources
        cursor.close()
        conn.close()

    # Convert SQL rows into Python dictionaries
    return [
        {
            "supplier_name": row[0],
            "delayed_po_count": int(row[1]),
            "average_days_delayed": float(row[2] or 0),
            "max_days_delayed": int(row[3] or 0),
        }
        for row in rows
    ]

# Function to calculate supplier performance using purchase order data
def fetch_supplier_performance() -> list:
    conn = get_connection()
    cursor = conn.cursor()

    query = """
        SELECT
            s.name AS supplier_name,
            COUNT(po.id) AS total_purchase_orders,
            SUM(
                CASE
                    WHEN po.actual_delivery_date IS NULL
                    AND po.expected_delivery_date < CURRENT_DATE
                    THEN 1
                    ELSE 0
                END
            ) AS delayed_purchase_orders,
            SUM(
                CASE
                    WHEN po.actual_delivery_date IS NOT NULL
                    THEN 1
                    ELSE 0
                END
            ) AS delivered_purchase_orders,
            SUM(
                CASE
                    WHEN po.actual_delivery_date IS NOT NULL
                    AND po.actual_delivery_date <= po.expected_delivery_date
                    THEN 1
                    ELSE 0
                END
            ) AS on_time_deliveries,
            SUM(po.total_amount) AS total_spend,
            SUM(
                CASE
                    WHEN po.actual_delivery_date IS NOT NULL
                    AND po.expected_delivery_date IS NULL
                    THEN 1
                    ELSE 0
                END
            ) AS deliveries_without_due_date
        FROM suppliers s
        LEFT JOIN purchase_orders po
        ON s.id = po.supplier_id
        GROUP BY s.name
        ORDER BY delayed_purchase_orders DESC, total_spend DESC
    """

    try:
        cursor.execute(query)
        rows = cursor.fetchall()
    finally:
        cursor.close()
        conn.close()

    # The rate is measured only on deliveries that had a due date: one
    # without can't be judged on time or late, and counting it as late
    # (which `actual <= NULL` would) can flag a reliable supplier.
    results = []
    for row in rows:
        delivered = int(row[3] or 0)
        undated = int(row[6] or 0)
        on_time = int(row[4] or 0)
        results.append(
            {
                "supplier_name": row[0],
                "total_purchase_orders": int(row[1] or 0),
                "delayed_purchase_orders": int(row[2] or 0),
                "delivered_purchase_orders": delivered,
                "on_time_deliveries": on_time,
                "total_spend": float(row[5] or 0),
                "on_time_delivery_rate": round((on_time / ((delivered - undated) or 1)) * 100, 2),
                "deliveries_without_due_date": undated,
            }
        )
    return results


# Function to calculate procurement spend by supplier
def fetch_procurement_spend_by_supplier() -> list:
    conn = get_connection()
    cursor = conn.cursor()

    query = """
        SELECT
            s.name AS supplier_name,
            SUM(po.total_amount) AS total_spend
        FROM purchase_orders po
        JOIN suppliers s
        ON po.supplier_id = s.id
        GROUP BY s.name
        ORDER BY total_spend DESC
    """

    try:
        cursor.execute(query)
        rows = cursor.fetchall()
    finally:
        cursor.close()
        conn.close()

    return [
        {
            "supplier_name": row[0],
            "total_spend": float(row[1] or 0),
        }
        for row in rows
    ]


# Function to recommend reorder quantities for low-stock items
def fetch_reorder_recommendations() -> list:
    # This is a stock target. Check incoming orders separately before buying.
    conn = get_connection()
    cursor = conn.cursor()

    query = """
        SELECT
            item_name,
            category,
            current_stock,
            reorder_point,
            safety_stock,
            (reorder_point + safety_stock - current_stock) AS recommended_order_quantity
        FROM inventory
        WHERE current_stock <= reorder_point
    """

    try:
        cursor.execute(query)
        rows = cursor.fetchall()
    finally:
        cursor.close()
        conn.close()

    # A NULL safety stock makes the SQL quantity NULL. It stays None and is
    # flagged - never filled in with a guessed safety stock.
    return [
        {
            "item_name": row[0],
            "category": row[1],
            "current_stock": row[2],
            "reorder_point": row[3],
            "safety_stock": row[4],
            "recommended_order_quantity": row[5],
            "data_quality_issues": (
                ["Safety stock is missing, so the order quantity can't be computed."] if row[4] is None else []
            ),
        }
        for row in rows
    ]


# Missing values the rules depend on. schema.sql forbids all three; the
# database this project was first built on allows them (appendix B 4.13).
def fetch_data_quality_issues() -> list:
    conn = get_connection()
    cursor = conn.cursor()

    try:
        cursor.execute(
            """
            SELECT item_name FROM inventory
            WHERE safety_stock IS NULL
            ORDER BY item_name
            """
        )
        missing_safety_stock = cursor.fetchall()
        cursor.execute(
            """
            SELECT id, item_name, actual_delivery_date IS NULL AS is_open FROM purchase_orders
            WHERE expected_delivery_date IS NULL
            ORDER BY id
            """
        )
        missing_due_date = cursor.fetchall()
        cursor.execute(
            """
            SELECT id, item_name FROM purchase_orders
            WHERE supplier_id IS NULL
            ORDER BY id
            """
        )
        missing_supplier = cursor.fetchall()
    finally:
        cursor.close()
        conn.close()

    issues = [
        {
            "issue": "missing_safety_stock",
            "reference": row[0],
            "impact": "No recommended order quantity; a reorder requisition can't be raised.",
        }
        for row in missing_safety_stock
    ]
    issues += [
        {
            "issue": "missing_expected_delivery_date",
            "reference": f"PO #{int(row[0])} ({row[1]})",
            "impact": (
                "Open: can't be judged late or on schedule."
                if row[2]
                else "Delivered: left out of the supplier's on-time rate."
            ),
        }
        for row in missing_due_date
    ]
    issues += [
        {
            "issue": "missing_supplier",
            "reference": f"PO #{int(row[0])} ({row[1]})",
            "impact": "Left out of every supplier metric and the risk register.",
        }
        for row in missing_supplier
    ]
    return issues


# Testing commands:
# uv run python -c "from app.services.procurement_metrics_service import fetch_low_stock_items; print(fetch_low_stock_items())"
# uv run python -c "from app.services.procurement_metrics_service import fetch_delayed_purchase_orders; print(fetch_delayed_purchase_orders())"
# uv run python -c "from app.services.procurement_metrics_service import fetch_supplier_performance; print(fetch_supplier_performance())"
# uv run python -c "from app.services.procurement_metrics_service import fetch_reorder_recommendations; print(fetch_reorder_recommendations())"
# uv run python -c "from app.services.procurement_metrics_service import fetch_procurement_spend_by_supplier; print(fetch_procurement_spend_by_supplier())"