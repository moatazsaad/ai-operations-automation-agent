"""Create the schema and fill it with synthetic data.

Every name and number here is invented. Nothing comes from a real company.
The random seed is fixed, so every run produces the same dataset, and dates
are relative to today, so there are always some late purchase orders to find.

Usage:
    python -m app.database.seed_synthetic          # uses DATABASE_URL from .env
"""

import random
from datetime import date, timedelta
from pathlib import Path

from app.database.db import get_connection

SEED = 42
SCHEMA = Path(__file__).with_name("schema.sql")

SUPPLIERS = [
    "Apex Conduit Co.", "Bluegrass Electrical Supply", "Cedar Ridge Wire & Cable",
    "Delta Switchgear Partners", "Eastline Fasteners", "Fulton Lighting Group",
    "Granite Industrial Supply", "Harbor Transformer Works", "Ironwood Fittings",
    "Juniper Power Products", "Keystone Cable Tray", "Lakeside Breaker Supply",
    "Meridian Grounding Systems", "Northgate Enclosures", "Oakmont Busway",
    "Pinecrest Electrical", "Quarry Road Hardware", "Riverbend UPS Systems",
    "Summit Panelboards", "Tidewater Industrial",
]

INVENTORY_ITEMS = [
    ("EMT Conduit 3/4 in", "Conduit"), ("EMT Conduit 2 in", "Conduit"),
    ("PVC Conduit 4 in", "Conduit"), ("THHN Wire 12 AWG", "Wire & Cable"),
    ("THHN Wire 4/0 AWG", "Wire & Cable"), ("MC Cable 12/2", "Wire & Cable"),
    ("Cable Tie 24 in Black", "Fasteners"), ("Hex Nut 3/8-16 Zinc", "Fasteners"),
    ("Strut Channel 1-5/8 in", "Support"), ("Beam Clamp 3/8 in", "Support"),
    ("Pull Box 12x12x6 NEMA 1", "Enclosures"), ("Junction Box 4 in Square", "Enclosures"),
    ("Ground Rod 5/8 x 10 ft", "Grounding"), ("Ground Lug 2 AWG", "Grounding"),
    ("Breaker 20A 1P", "Distribution"), ("Breaker 100A 3P", "Distribution"),
    ("LED Troffer 2x4", "Lighting"), ("Exit Sign LED", "Lighting"),
    ("Cable Tray 24 in Ladder", "Support"), ("Wire Connector Yellow", "Fasteners"),
]

CUSTOMERS = [f"Customer {chr(65 + i)}" for i in range(12)]
PRODUCTS = [
    ("Panel Assembly", "Distribution"), ("Lighting Package", "Lighting"),
    ("Grounding Kit", "Grounding"), ("Conduit Bundle", "Conduit"),
    ("Cable Pack", "Wire & Cable"), ("Enclosure Set", "Enclosures"),
]


def build_rows(rng: random.Random, today: date) -> dict:
    """Return every table's rows as plain tuples (no database needed)."""
    rows = {"suppliers": [(name,) for name in SUPPLIERS]}

    # Each supplier gets a reliability score, so some are clearly worse than others.
    reliability = {i + 1: rng.uniform(0.55, 0.97) for i in range(len(SUPPLIERS))}

    pos = []
    for _ in range(300):
        supplier_id = rng.randint(1, len(SUPPLIERS))
        item, _category = rng.choice(INVENTORY_ITEMS)
        ordered = today - timedelta(days=rng.randint(5, 180))
        expected = ordered + timedelta(days=rng.randint(7, 60))
        if expected >= today:
            actual, status = None, "open"
        elif rng.random() < reliability[supplier_id]:
            actual = expected - timedelta(days=rng.randint(0, 5))   # on time or early
            status = "delivered"
        elif rng.random() < 0.5:
            actual = expected + timedelta(days=rng.randint(1, 20))  # delivered late
            if actual > today:
                actual = today
            status = "delivered"
        else:
            actual, status = None, "open"                            # still late
        amount = round(rng.uniform(250, 48000), 2)
        pos.append((supplier_id, item, ordered, expected, actual, status, amount))
    rows["purchase_orders"] = pos

    inv = []
    for item, category in INVENTORY_ITEMS:
        reorder_point = rng.randint(20, 200)
        safety_stock = rng.randint(5, reorder_point // 2)
        # About a third of items sit at or below their reorder point.
        if rng.random() < 0.35:
            current = rng.randint(0, reorder_point)
        else:
            current = rng.randint(reorder_point + 1, reorder_point * 3)
        inv.append((item, category, current, reorder_point, safety_stock))
    rows["inventory"] = inv

    rows["customers"] = [(name,) for name in CUSTOMERS]
    rows["products"] = PRODUCTS
    orders = []
    for _ in range(400):
        orders.append((
            rng.randint(1, len(CUSTOMERS)),
            rng.randint(1, len(PRODUCTS)),
            today - timedelta(days=rng.randint(0, 120)),
            rng.choices(["completed", "pending", "cancelled"], [0.8, 0.12, 0.08])[0],
            round(rng.uniform(500, 25000), 2),
        ))
    rows["orders"] = orders
    return rows


INSERTS = {
    "suppliers": "INSERT INTO suppliers (name) VALUES (%s)",
    "customers": "INSERT INTO customers (name) VALUES (%s)",
    "products": "INSERT INTO products (name, category) VALUES (%s, %s)",
    "purchase_orders": (
        "INSERT INTO purchase_orders (supplier_id, item_name, order_date, "
        "expected_delivery_date, actual_delivery_date, status, total_amount) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s)"
    ),
    "inventory": (
        "INSERT INTO inventory (item_name, category, current_stock, reorder_point, "
        "safety_stock) VALUES (%s, %s, %s, %s, %s)"
    ),
    "orders": (
        "INSERT INTO orders (customer_id, product_id, order_date, status, total_amount) "
        "VALUES (%s, %s, %s, %s, %s)"
    ),
}
ORDER = ["suppliers", "customers", "products", "purchase_orders", "inventory", "orders"]


def seed(seed: int = SEED, today: date | None = None) -> dict:
    """Recreate the schema and load the synthetic data. Returns row counts."""
    rows = build_rows(random.Random(seed), today or date.today())
    conn = get_connection()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(SCHEMA.read_text(encoding="utf-8"))
            for table in ORDER:
                cur.executemany(INSERTS[table], rows[table])
    finally:
        conn.close()
    return {table: len(rows[table]) for table in ORDER}


if __name__ == "__main__":
    for table, count in seed().items():
        print(f"{table:16} {count:>4} rows")
