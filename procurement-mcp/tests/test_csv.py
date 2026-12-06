"""Loading your own CSV exports."""

from datetime import date

import pytest

from procurement_mcp import queries
from procurement_mcp.data import DataError, load_csv_dir, load_synthetic, write_sample_csv

AS_OF = date(2026, 6, 15)


def write(folder, name, text):
    (folder / name).write_text(text, encoding="utf-8")


def test_sample_csv_round_trips_to_the_same_answers(tmp_path):
    write_sample_csv(tmp_path, AS_OF)
    from_csv = load_csv_dir(tmp_path, AS_OF)
    built_in = load_synthetic(AS_OF)
    for fn in (queries.delayed_purchase_orders, queries.top_delayed_suppliers,
               queries.supplier_performance):
        assert fn(from_csv.conn, AS_OF) == fn(built_in.conn, AS_OF)
    for fn in (queries.spend_by_supplier, queries.low_stock_items, queries.reorder_recommendations):
        assert fn(from_csv.conn) == fn(built_in.conn)


def test_messy_export_formats_are_accepted(tmp_path):
    # Mixed-case headers with spaces, US dates, dollar signs and thousands separators.
    write(tmp_path, "purchase_orders.csv",
          "PO Number,Supplier,Item,Order Date,Expected Delivery Date,Actual Delivery Date,Amount\n"
          '1001,Acme,Conduit,05/01/2026,05/20/2026,,"$12,500.00"\n'
          "1002,Acme,Wire,2026-05-02,2026-05-10,2026-05-09,300\n")
    ds = load_csv_dir(tmp_path, AS_OF)
    (late,) = queries.delayed_purchase_orders(ds.conn, AS_OF)
    assert late["po_number"] == "1001"
    assert late["expected_delivery_date"] == "2026-05-20"
    assert late["total_amount"] == 12500.0
    assert queries.spend_by_supplier(ds.conn) == [{"supplier_name": "Acme", "total_spend": 12800.0}]


def test_inventory_is_optional(tmp_path):
    write(tmp_path, "purchase_orders.csv",
          "po_number,supplier,item,expected_delivery_date,amount\n1,S,A,2026-01-01,10\n")
    ds = load_csv_dir(tmp_path, AS_OF)
    assert queries.low_stock_items(ds.conn) == []
    assert any("inventory.csv" in n for n in ds.notes)


@pytest.mark.parametrize("csv_text, message", [
    ("po_number,supplier,item,amount\n1,S,A,10\n", "missing column(s): expected_delivery_date"),
    ("po_number,supplier,item,expected_delivery_date,amount\n1,S,A,next week,10\n", "can't read date"),
    ("po_number,supplier,item,expected_delivery_date,amount\n1,S,A,2026-01-01,ten\n", "is not a number"),
    ("po_number,supplier,item,expected_delivery_date,amount\n1,S,A,2026-01-01,-5\n", "is negative"),
    ("po_number,supplier,item,expected_delivery_date,amount\n1,,A,2026-01-01,5\n", "'supplier' is empty"),
    ("po_number,supplier,item,expected_delivery_date,amount\n", "No purchase orders"),
])
def test_bad_input_gives_a_clear_error(tmp_path, csv_text, message):
    write(tmp_path, "purchase_orders.csv", csv_text)
    with pytest.raises(DataError) as e:
        load_csv_dir(tmp_path, AS_OF)
    assert message in str(e.value)


def test_error_names_the_line(tmp_path):
    write(tmp_path, "purchase_orders.csv",
          "po_number,supplier,item,expected_delivery_date,amount\n"
          "1,S,A,2026-01-01,5\n2,S,B,2026-01-02,oops\n")
    with pytest.raises(DataError, match="line 3"):
        load_csv_dir(tmp_path, AS_OF)


def test_stock_must_be_whole_numbers(tmp_path):
    write(tmp_path, "purchase_orders.csv",
          "po_number,supplier,item,expected_delivery_date,amount\n1,S,A,2026-01-01,5\n")
    write(tmp_path, "inventory.csv",
          "item,category,current_stock,reorder_point,safety_stock\nA,Misc,2.5,10,3\n")
    with pytest.raises(DataError, match="whole number"):
        load_csv_dir(tmp_path, AS_OF)


def test_missing_purchase_orders_file(tmp_path):
    with pytest.raises(DataError, match="--write-sample-csv"):
        load_csv_dir(tmp_path, AS_OF)
