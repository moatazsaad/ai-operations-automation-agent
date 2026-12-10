"""MCP server exposing procurement tools over stdio.

    procurement-mcp                          # built-in synthetic data
    procurement-mcp --data-dir ./exports     # your purchase_orders.csv (+ inventory.csv)
    procurement-mcp --write-sample-csv ./sample   # write the CSV format, then exit
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from typing import Any

from mcp.server.fastmcp import FastMCP

from procurement_mcp import __version__, queries
from procurement_mcp.data import DataError, Dataset, load_csv_dir, load_synthetic, write_sample_csv

INSTRUCTIONS = (
    "Procurement data tools. Every number in a tool result was computed by SQL over the "
    "loaded data. Report the numbers as returned: do not estimate, recalculate, re-rank "
    "or invent values or columns. If a tool returns an empty list, say no matching data "
    "was found. Lateness is measured against the as_of_date from get_data_summary."
)


def create_server(ds: Dataset) -> FastMCP:
    mcp = FastMCP("procurement", instructions=INSTRUCTIONS)

    @mcp.tool()
    def get_data_summary() -> dict[str, Any]:
        """What data is loaded: source, as-of date used for lateness, number of purchase
        orders and suppliers, order date range, total PO spend, late POs, inventory items.
        Call this first if unsure what the data covers."""
        summary = queries.data_summary(ds.conn, ds.as_of)
        summary["source"] = ds.source
        if ds.notes:
            summary["notes"] = ds.notes
        return summary

    @mcp.tool()
    def get_delayed_purchase_orders() -> list[dict[str, Any]]:
        """Purchase orders that are late: not delivered and past their expected delivery
        date. Sorted by days late, worst first. Use for 'late POs', 'overdue orders',
        'what's behind schedule'."""
        return queries.delayed_purchase_orders(ds.conn, ds.as_of)

    @mcp.tool()
    def get_top_delayed_suppliers(limit: int = 5) -> list[dict[str, Any]]:
        """Suppliers ranked by number of late purchase orders, then by the worst delay in
        days. The result is already ranked: keep this order. Use for 'worst suppliers',
        'who is late the most'."""
        return queries.top_delayed_suppliers(ds.conn, ds.as_of, limit)

    @mcp.tool()
    def get_supplier_performance() -> list[dict[str, Any]]:
        """Scorecard for every supplier: total, late, delivered and on-time purchase orders,
        on-time delivery rate (% of delivered orders that arrived on or before the expected
        date) and total spend."""
        return queries.supplier_performance(ds.conn, ds.as_of)

    @mcp.tool()
    def get_procurement_spend_by_supplier() -> list[dict[str, Any]]:
        """Total purchase order spend per supplier, highest first."""
        return queries.spend_by_supplier(ds.conn)

    @mcp.tool()
    def get_low_stock_items() -> list[dict[str, Any]]:
        """Inventory items at or below their reorder point."""
        return queries.low_stock_items(ds.conn)

    @mcp.tool()
    def get_reorder_recommendations() -> list[dict[str, Any]]:
        """Low-stock items with a recommended order quantity:
        reorder point + safety stock - current stock."""
        return queries.reorder_recommendations(ds.conn)

    return mcp


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="procurement-mcp", description=__doc__.splitlines()[0])
    p.add_argument("--data-dir", help="folder with purchase_orders.csv and optional inventory.csv")
    p.add_argument("--as-of", type=date.fromisoformat,
                   help="date to measure lateness against, YYYY-MM-DD (default: today). "
                        "Use your export date for an older export.")
    p.add_argument("--write-sample-csv", metavar="FOLDER",
                   help="write the synthetic data as CSV files in FOLDER, then exit")
    p.add_argument("--version", action="version", version=f"procurement-mcp {__version__}")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    # stdout carries the MCP protocol, so every message for people goes to stderr.
    if args.write_sample_csv:
        for path in write_sample_csv(args.write_sample_csv, args.as_of):
            print(f"wrote {path}", file=sys.stderr)
        return
    try:
        ds = load_csv_dir(args.data_dir, args.as_of) if args.data_dir else load_synthetic(args.as_of)
    except DataError as e:
        print(f"procurement-mcp: {e}", file=sys.stderr)
        raise SystemExit(2) from None
    create_server(ds).run()


if __name__ == "__main__":
    main()
