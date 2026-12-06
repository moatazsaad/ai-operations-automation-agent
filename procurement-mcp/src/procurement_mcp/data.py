"""Load purchase orders and inventory into an in-memory SQLite database.

Two sources:
- the built-in synthetic dataset (default), or
- a folder with `purchase_orders.csv` and, optionally, `inventory.csv`,
  such as an export from your ERP.

The database lives in memory and is rebuilt on every start, so the CSV files
are never modified.
"""

from __future__ import annotations

import csv
import sqlite3
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from procurement_mcp import synthetic

SCHEMA = """
CREATE TABLE suppliers (
    id    INTEGER PRIMARY KEY,
    name  TEXT NOT NULL UNIQUE
);
CREATE TABLE purchase_orders (
    id                      INTEGER PRIMARY KEY,
    po_number               TEXT NOT NULL,
    supplier_id             INTEGER NOT NULL REFERENCES suppliers(id),
    item_name               TEXT NOT NULL,
    order_date              TEXT,
    expected_delivery_date  TEXT NOT NULL,
    actual_delivery_date    TEXT,               -- NULL = not delivered yet
    total_amount            REAL NOT NULL CHECK (total_amount >= 0)
);
CREATE TABLE inventory (
    id             INTEGER PRIMARY KEY,
    item_name      TEXT NOT NULL,
    category       TEXT NOT NULL,
    current_stock  INTEGER NOT NULL CHECK (current_stock >= 0),
    reorder_point  INTEGER NOT NULL CHECK (reorder_point >= 0),
    safety_stock   INTEGER NOT NULL CHECK (safety_stock >= 0)
);
"""

PO_COLUMNS = ["po_number", "supplier", "item", "order_date",
              "expected_delivery_date", "actual_delivery_date", "amount"]
PO_REQUIRED = ["po_number", "supplier", "item", "expected_delivery_date", "amount"]
INVENTORY_COLUMNS = ["item", "category", "current_stock", "reorder_point", "safety_stock"]

DATE_FORMATS = ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y")


class DataError(ValueError):
    """A problem with the input data, worded for the person who exported it."""


@dataclass
class Dataset:
    conn: sqlite3.Connection
    source: str
    as_of: date
    has_inventory: bool
    notes: list[str] = field(default_factory=list)


def parse_date(value: str, where: str) -> str | None:
    """Return an ISO date string, or None for a blank cell."""
    value = (value or "").strip()
    if not value:
        return None
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            continue
    raise DataError(f"{where}: can't read date {value!r}. Use YYYY-MM-DD or MM/DD/YYYY.")


def parse_number(value, where: str, integer: bool = False):
    text = str(value if value is not None else "").strip().replace("$", "").replace(",", "")
    if not text:
        raise DataError(f"{where}: value is empty.")
    try:
        number = float(text)
    except ValueError:
        raise DataError(f"{where}: {value!r} is not a number.") from None
    if number < 0:
        raise DataError(f"{where}: {value!r} is negative.")
    if integer:
        if number != int(number):
            raise DataError(f"{where}: {value!r} should be a whole number.")
        return int(number)
    return round(number, 2)


def _connect() -> sqlite3.Connection:
    # Read-only after loading, so sharing one connection across threads is safe.
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.executescript(SCHEMA)
    return conn


def build_database(purchase_orders: list[dict], inventory: list[dict] | None,
                   source: str, as_of: date, origin: str = "row") -> Dataset:
    """Validate rows (dicts in the CSV format) and load them. Raises DataError."""
    if not purchase_orders:
        raise DataError("No purchase orders found.")
    conn = _connect()
    supplier_ids: dict[str, int] = {}
    with conn:
        for i, row in enumerate(purchase_orders, start=2):
            where = f"purchase_orders {origin} {i}"
            for col in PO_REQUIRED:
                if not str(row.get(col) or "").strip():
                    raise DataError(f"{where}: column '{col}' is empty.")
            supplier = str(row["supplier"]).strip()
            if supplier not in supplier_ids:
                cur = conn.execute("INSERT INTO suppliers (name) VALUES (?)", (supplier,))
                supplier_ids[supplier] = cur.lastrowid
            conn.execute(
                "INSERT INTO purchase_orders (po_number, supplier_id, item_name, order_date, "
                "expected_delivery_date, actual_delivery_date, total_amount) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    str(row["po_number"]).strip(),
                    supplier_ids[supplier],
                    str(row["item"]).strip(),
                    parse_date(str(row.get("order_date") or ""), where),
                    parse_date(str(row["expected_delivery_date"]), where),
                    parse_date(str(row.get("actual_delivery_date") or ""), where),
                    parse_number(row["amount"], f"{where}, amount"),
                ),
            )
        for i, row in enumerate(inventory or [], start=2):
            where = f"inventory {origin} {i}"
            for col in INVENTORY_COLUMNS:
                if not str(row.get(col) if row.get(col) is not None else "").strip():
                    raise DataError(f"{where}: column '{col}' is empty.")
            conn.execute(
                "INSERT INTO inventory (item_name, category, current_stock, reorder_point, "
                "safety_stock) VALUES (?, ?, ?, ?, ?)",
                (
                    str(row["item"]).strip(),
                    str(row["category"]).strip(),
                    parse_number(row["current_stock"], f"{where}, current_stock", integer=True),
                    parse_number(row["reorder_point"], f"{where}, reorder_point", integer=True),
                    parse_number(row["safety_stock"], f"{where}, safety_stock", integer=True),
                ),
            )
    return Dataset(conn, source, as_of, has_inventory=bool(inventory))


def load_synthetic(as_of: date | None = None) -> Dataset:
    as_of = as_of or date.today()
    pos, inv = synthetic.build(as_of)
    return build_database(pos, inv, "built-in synthetic data (invented, fixed seed)", as_of)


def _read_csv(path: Path, columns: list[str], required: list[str]) -> list[dict]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise DataError(f"{path.name} is empty.")
        # Headers are matched without regard to case or surrounding spaces.
        mapping = {h: h.strip().lower().replace(" ", "_") for h in reader.fieldnames}
        missing = [c for c in required if c not in mapping.values()]
        if missing:
            raise DataError(
                f"{path.name} is missing column(s): {', '.join(missing)}. "
                f"Expected headers: {', '.join(columns)}."
            )
        return [{mapping[k]: v for k, v in row.items() if k is not None} for row in reader]


def load_csv_dir(folder: str | Path, as_of: date | None = None) -> Dataset:
    folder = Path(folder).expanduser()
    po_path = folder / "purchase_orders.csv"
    if not po_path.is_file():
        raise DataError(f"{po_path} not found. Run with --write-sample-csv to see the format.")
    pos = _read_csv(po_path, PO_COLUMNS, PO_REQUIRED)
    inv_path = folder / "inventory.csv"
    inv = _read_csv(inv_path, INVENTORY_COLUMNS, INVENTORY_COLUMNS) if inv_path.is_file() else None
    ds = build_database(pos, inv, f"CSV files in {folder}", as_of or date.today(), origin="line")
    if inv is None:
        ds.notes.append("No inventory.csv: the low-stock and reorder tools have no data.")
    return ds


def write_sample_csv(folder: str | Path, as_of: date | None = None) -> list[Path]:
    """Write the synthetic data as CSV files: a working template for your own export."""
    folder = Path(folder).expanduser()
    folder.mkdir(parents=True, exist_ok=True)
    pos, inv = synthetic.build(as_of or date.today())
    written = []
    for name, rows, columns in (("purchase_orders.csv", pos, PO_COLUMNS),
                                ("inventory.csv", inv, INVENTORY_COLUMNS)):
        path = folder / name
        with path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)
        written.append(path)
    return written
