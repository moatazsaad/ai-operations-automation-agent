"""End to end: start the real server over stdio and call it like an MCP client does."""

import json
import sys

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

EXPECTED_TOOLS = {
    "get_data_summary",
    "get_delayed_purchase_orders",
    "get_top_delayed_suppliers",
    "get_supplier_performance",
    "get_procurement_spend_by_supplier",
    "get_low_stock_items",
    "get_reorder_recommendations",
}


def call_server(args, steps):
    async def run():
        params = StdioServerParameters(command=sys.executable, args=["-m", "procurement_mcp", *args])
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                init = await session.initialize()
                return await steps(session, init)
    return anyio.run(run)


def payload(result):
    assert not result.isError, result.content
    if result.structuredContent is not None:
        return result.structuredContent.get("result", result.structuredContent)
    return json.loads(result.content[0].text)


def test_lists_the_procurement_tools_with_instructions():
    async def steps(session, init):
        tools = await session.list_tools()
        return init.instructions, {t.name: t.description for t in tools.tools}
    instructions, tools = call_server(["--as-of", "2026-06-15"], steps)
    assert set(tools) == EXPECTED_TOOLS
    assert all(tools.values()), "every tool needs a description the model can read"
    assert "do not estimate" in instructions


def test_tool_calls_return_sql_results():
    async def steps(session, init):
        summary = payload(await session.call_tool("get_data_summary", {}))
        top = payload(await session.call_tool("get_top_delayed_suppliers", {"limit": 3}))
        return summary, top
    summary, top = call_server(["--as-of", "2026-06-15"], steps)
    assert summary["purchase_orders"] == 300
    assert summary["as_of_date"] == "2026-06-15"
    assert "synthetic" in summary["source"]
    assert 0 < len(top) <= 3


def test_csv_folder(tmp_path):
    (tmp_path / "purchase_orders.csv").write_text(
        "po_number,supplier,item,expected_delivery_date,amount\n7,Acme,Conduit,2026-05-01,99.5\n",
        encoding="utf-8")
    async def steps(session, init):
        return payload(await session.call_tool("get_delayed_purchase_orders", {}))
    (po,) = call_server(["--data-dir", str(tmp_path), "--as-of", "2026-06-15"], steps)
    assert (po["po_number"], po["supplier_name"], po["days_late"]) == ("7", "Acme", 45)
