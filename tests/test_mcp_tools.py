"""The MCP tool inventory in app/mcp_server.py, and the two Phase 2 read
tools. Most tests use FastMCP's own list_tools(), i.e. what tools/list
advertises; the last two start the real subprocess through the filtered
client connection the API uses."""

import asyncio
import json
import os
import sys

import pytest

import app.mcp_server as mcp_server
from app.read_only_mcp import ReadOnlyMCPServer
from app.agent import mcp_server_params
from app.security import READ_ONLY_BLOCKED_MCP_TOOLS

READ_TOOLS = {
    "get_total_revenue", "get_top_customers", "get_top_products", "get_total_orders",
    "get_average_order_value", "get_delayed_purchase_orders", "get_low_stock_items",
    "get_supplier_performance", "get_procurement_spend_by_supplier", "get_reorder_recommendations",
    "get_top_delayed_suppliers", "get_risk_register", "get_item_supply_chain",
}


@pytest.fixture(scope="module")
def tools():
    return {tool.name: tool for tool in asyncio.run(mcp_server.mcp.list_tools())}


def test_tool_inventory_is_exactly_the_read_tools_plus_the_blocked_write_tools(tools):
    """Drift guard: a new tool must be classified as read or write here."""
    assert set(tools) == READ_TOOLS | set(READ_ONLY_BLOCKED_MCP_TOOLS)
    assert READ_TOOLS.isdisjoint(READ_ONLY_BLOCKED_MCP_TOOLS)
    assert len(tools) == 16


@pytest.mark.parametrize("name", ["get_risk_register", "get_item_supply_chain"])
def test_risk_tools_are_read_tools_with_a_routing_description(tools, name):
    assert name not in READ_ONLY_BLOCKED_MCP_TOOLS
    assert "Returns" in (tools[name].description or "")


def test_risk_register_tool_returns_the_prioritized_register():
    register = mcp_server.get_risk_register()

    assert register[0]["risk_key"] == "inventory_no_inbound:Hydraulic Hoses"
    assert register[0]["inventory_status"] == "stockout"


def test_item_supply_chain_for_an_item_with_an_alternative_supplier():
    chain = mcp_server.get_item_supply_chain("Steel Brackets")

    assert chain["found"] is True
    assert chain["inventory"]["inventory_status"] == "low_stock"
    assert chain["inventory"]["recommended_order_quantity"] == 25
    statuses = {po["purchase_order_id"]: (po["supplier_name"], po["delivery_status"]) for po in chain["purchase_orders"]}
    assert statuses == {
        1: ("Acme Robotics", "delayed"),
        2: ("Acme Robotics", "delayed"),
        14: ("Summit Materials", "delivered_on_time"),
    }
    assert chain["qualified_suppliers"] == ["Summit Materials"]


def test_item_supply_chain_for_a_healthy_item():
    chain = mcp_server.get_item_supply_chain("LED Modules")

    assert chain["inventory"]["inventory_status"] == "healthy"
    assert chain["inventory"]["recommended_order_quantity"] == 0
    assert {po["delivery_status"] for po in chain["purchase_orders"]} == {"delayed", "delivered_late"}


def test_item_supply_chain_for_a_stockout_with_no_history():
    chain = mcp_server.get_item_supply_chain("Hydraulic Hoses")

    assert chain["inventory"]["inventory_status"] == "stockout"
    assert chain["purchase_orders"] == []
    assert chain["qualified_suppliers"] == []


@pytest.mark.parametrize("name", ["Unobtainium", "", "x" * 10_000, "Steel Brackets'; DROP TABLE inventory;--"])
def test_item_supply_chain_for_unknown_input_is_a_clean_not_found(name):
    chain = mcp_server.get_item_supply_chain(name)

    assert chain["found"] is False
    assert len(chain["item_name"]) <= 200


# --- The real subprocess, launched the way the API launches it -----------------


def test_subprocess_gets_this_processs_database_url():
    """The mcp SDK passes only an allowlist of the environment; without the
    explicit DATABASE_URL the tools would load .env and could read another
    database (appendix B 3.14, fixed)."""
    params = mcp_server_params()

    assert params["env"]["DATABASE_URL"] == os.environ["DATABASE_URL"]
    assert params["command"] == sys.executable


def test_read_only_subprocess_hides_write_tools_and_reads_the_test_database():
    async def exercise():
        server = ReadOnlyMCPServer(params=mcp_server_params(), name="test-readonly")
        async with server:
            listed = {tool.name for tool in await server.list_tools()}
            result = await server.call_tool("get_item_supply_chain", {"item_name": "Hydraulic Hoses"})
        return listed, json.loads(result.content[0].text)

    listed, chain = asyncio.run(exercise())

    assert listed == READ_TOOLS
    # Same answer as in-process, i.e. the subprocess read ai_ops_test.
    assert chain == json.loads(json.dumps(mcp_server.get_item_supply_chain("Hydraulic Hoses"), default=str))


@pytest.mark.parametrize("name", [*READ_ONLY_BLOCKED_MCP_TOOLS, "new_unclassified_tool"])
def test_read_only_client_rejects_direct_calls_before_contacting_the_server(name):
    server = ReadOnlyMCPServer(params=mcp_server_params(), name="test-readonly")
    with pytest.raises(PermissionError, match="read-only"):
        asyncio.run(server.call_tool(name, {}))
