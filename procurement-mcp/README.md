# procurement-mcp

An [MCP](https://modelcontextprotocol.io) server that gives any AI assistant procurement tools: late purchase orders, supplier delays and on-time rates, spend by supplier, low stock and reorder quantities.

**Every number comes from SQL, never from the model.** The assistant only decides which tool to call. The tool runs a SQL query over your data and returns the result, and the server tells the model to report it as is.

It's the tool layer of the [AI Operations Automation Agent](../README.md), packaged on its own: no PostgreSQL, no API keys, no web app. It starts with built-in synthetic data, or reads your own CSV export.

> **v0.1.** Works and is tested, but it's new. Issues and feedback are welcome.

## Quick start

You need [uv](https://docs.astral.sh/uv/getting-started/installation/). Nothing else to install.

**Claude Code**

```bash
claude mcp add procurement -- uvx --from "git+https://github.com/moatazsaad/ai-operations-automation-agent@procurement-mcp-v0.1.0#subdirectory=procurement-mcp" procurement-mcp
```

**Claude Desktop** (Settings → Developer → Edit Config), or any client that uses the same `mcpServers` format:

```json
{
  "mcpServers": {
    "procurement": {
      "command": "uvx",
      "args": [
        "--from",
        "git+https://github.com/moatazsaad/ai-operations-automation-agent@procurement-mcp-v0.1.0#subdirectory=procurement-mcp",
        "procurement-mcp"
      ]
    }
  }
}
```

Then ask: *"Which suppliers have the worst delays?"*, *"What should we reorder?"*, *"Show me late POs over $20,000."*

## Use your own data

Put one or two CSV files in a folder and add `--data-dir` to the command:

```json
"args": ["--from", "git+https://...", "procurement-mcp", "--data-dir", "C:/exports/procurement"]
```

| File | Columns | Required |
|---|---|---|
| `purchase_orders.csv` | `po_number`, `supplier`, `item`, `order_date`, `expected_delivery_date`, `actual_delivery_date`, `amount` | Yes. `order_date` and `actual_delivery_date` may be blank. Blank `actual_delivery_date` means not delivered yet. |
| `inventory.csv` | `item`, `category`, `current_stock`, `reorder_point`, `safety_stock` | No. Without it, the stock tools return nothing. |

- Headers ignore case and spaces: `Expected Delivery Date` works.
- Dates: `2026-05-20` or `05/20/2026`. Amounts: `12500`, `12,500.00` or `$12,500.00`.
- Bad rows stop the server with a message naming the file, line and problem.
- To see the format, write the synthetic data out as CSV: `procurement-mcp --write-sample-csv ./sample`
- For an older export, measure lateness against the export date: `--as-of 2026-05-31`.

The files are read once at startup into an in-memory database and never modified. Nothing is sent anywhere except what your MCP client sends to its own model.

## Tools

| Tool | Returns | Rule |
|---|---|---|
| `get_data_summary` | Source, as-of date, PO and supplier counts, date range, total spend | Call first to see what's loaded |
| `get_delayed_purchase_orders` | Late POs with days late, worst first | Not delivered and expected date before the as-of date |
| `get_top_delayed_suppliers` | Suppliers ranked by late POs, then worst delay | Same lateness rule |
| `get_supplier_performance` | Per supplier: total, late, delivered, on-time POs, on-time rate, spend | On time = delivered on or before the expected date. Rate is over delivered POs |
| `get_procurement_spend_by_supplier` | Total PO spend per supplier | Sum of PO amounts |
| `get_low_stock_items` | Items at or below reorder point | `current_stock <= reorder_point` |
| `get_reorder_recommendations` | Low-stock items with an order quantity | `reorder_point + safety_stock - current_stock` |

## Tests

```bash
pip install -e ".[test]"
pytest -q
```

The tests check each business rule on the synthetic data, load messy CSVs (US dates, dollar signs, mixed-case headers) and reject bad ones with clear errors. They also start the real server over stdio and call it the way an MCP client does. In the main repo's CI, a parity test checks that this server returns the same results as the demo's PostgreSQL service layer on the same data.

## Limitations

- One currency, and no units or quantities on PO lines yet, so there's no price-per-unit analysis.
- Supplier names must match exactly: `Acme Inc` and `ACME Inc.` count as two suppliers.
- No write tools. It only reads.

## License

MIT
