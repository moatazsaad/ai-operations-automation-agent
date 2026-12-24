"""Shared read-only client for guest chat, Slack, risk reviews and evaluations."""

from agents.mcp import MCPServerStdio, MCPServerStdioParams, create_static_tool_filter
from mcp.types import CallToolResult

# A new tool stays private until someone reviews it and adds it here.
READ_ONLY_TOOLS = frozenset({
    "get_total_revenue", "get_top_customers", "get_top_products", "get_total_orders",
    "get_average_order_value", "get_delayed_purchase_orders", "get_low_stock_items",
    "get_supplier_performance", "get_procurement_spend_by_supplier", "get_reorder_recommendations",
    "get_top_delayed_suppliers", "get_risk_register", "get_item_supply_chain",
})


class ReadOnlyMCPServer(MCPServerStdio):
    def __init__(self, *, params: MCPServerStdioParams, name: str):
        super().__init__(
            params=params, name=name, cache_tools_list=True,
            tool_filter=create_static_tool_filter(allowed_tool_names=sorted(READ_ONLY_TOOLS)),
        )

    async def call_tool(self, tool_name: str, arguments: dict | None, meta: dict | None = None) -> CallToolResult:
        # The SDK filter controls discovery. Check direct invocation here too.
        if tool_name not in READ_ONLY_TOOLS:
            raise PermissionError("Tool unavailable on the read-only connection")
        return await super().call_tool(tool_name, arguments, meta=meta)
