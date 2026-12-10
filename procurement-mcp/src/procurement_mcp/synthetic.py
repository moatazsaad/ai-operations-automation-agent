"""Synthetic procurement data. Every name and number is invented.

This reproduces the procurement half of the demo's seed script
(`app/database/seed_synthetic.py`) call for call: same seed, same random
draws, same rows. A parity test in the main repo checks that both give
identical tool results, so the standalone server and the live demo agree.
"""

from __future__ import annotations

import random
from datetime import date, timedelta

SEED = 42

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


def build(today: date, seed: int = SEED) -> tuple[list[dict], list[dict]]:
    """Return (purchase_orders, inventory) as lists of dicts in the CSV format."""
    rng = random.Random(seed)

    # Each supplier gets a reliability score, so some are clearly worse than others.
    reliability = {i + 1: rng.uniform(0.55, 0.97) for i in range(len(SUPPLIERS))}

    purchase_orders = []
    for n in range(300):
        supplier_id = rng.randint(1, len(SUPPLIERS))
        item, _category = rng.choice(INVENTORY_ITEMS)
        ordered = today - timedelta(days=rng.randint(5, 180))
        expected = ordered + timedelta(days=rng.randint(7, 60))
        if expected >= today:
            actual = None
        elif rng.random() < reliability[supplier_id]:
            actual = expected - timedelta(days=rng.randint(0, 5))   # on time or early
        elif rng.random() < 0.5:
            actual = expected + timedelta(days=rng.randint(1, 20))  # delivered late
            if actual > today:
                actual = today
        else:
            actual = None                                            # still late
        amount = round(rng.uniform(250, 48000), 2)
        purchase_orders.append({
            "po_number": f"PO-{n + 1:05d}",
            "supplier": SUPPLIERS[supplier_id - 1],
            "item": item,
            "order_date": ordered.isoformat(),
            "expected_delivery_date": expected.isoformat(),
            "actual_delivery_date": actual.isoformat() if actual else "",
            "amount": amount,
        })

    inventory = []
    for item, category in INVENTORY_ITEMS:
        reorder_point = rng.randint(20, 200)
        safety_stock = rng.randint(5, reorder_point // 2)
        # About a third of items sit at or below their reorder point.
        if rng.random() < 0.35:
            current = rng.randint(0, reorder_point)
        else:
            current = rng.randint(reorder_point + 1, reorder_point * 3)
        inventory.append({
            "item": item,
            "category": category,
            "current_stock": current,
            "reorder_point": reorder_point,
            "safety_stock": safety_stock,
        })

    return purchase_orders, inventory
