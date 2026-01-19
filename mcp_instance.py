from fastmcp import FastMCP

# This is the single, shared MCP instance for the entire application.
# Both main.py and tools.py will import this object.
mcp = FastMCP(name="SystemAlarmTools")

