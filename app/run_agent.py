import asyncio
import sys
from agents.mcp import MCPServerStdio
from app.agent import create_operations_agent, mcp_server_params, run_operations_chat

# Define main async function
async def main():
    user_request = " ".join(sys.argv[1:])
    if not user_request:
        user_request = "Generate a weekly sales report."
        
    # Same launch parameters as the API: this interpreter, this DATABASE_URL.
    params = mcp_server_params()

    # Create MCP stdio client that will connect to the MCP server process
    server = MCPServerStdio(params=params, cache_tools_list=True, name="operations-mcp")

    # Open MCP server connection
    async with server:
        
        # Build  agent and attach the connected MCP server
        agent = create_operations_agent(server)

        print(await run_operations_chat(agent, user_request))

if __name__ == "__main__":
    asyncio.run(main())
