import logging
# Import the shared MCP instance from our existing file
from mcp_instance import mcp
# We must import 'tools' here so that Python runs the file and the
# @mcp.tool() decorator gets executed, registering the tool.
import tools

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

if __name__ == "__main__":
    logger.info("Starting Standalone FastMCP Tool Server on port 5004...")
    # This runs the dedicated server for our tools
    mcp.run(transport="http", host="0.0.0.0", port=5004)

