"""Actual MCP server: read knowledge; create only an already-approved delivery task."""
from mcp.server.fastmcp import FastMCP
from typing import Any
from knowledge import retrieve
from store import create_task

mcp = FastMCP("presale-delivery")

@mcp.tool()
def search_knowledge(query: str, limit: int = 4) -> dict[str, Any]:
    """Retrieve scored excerpts from local fictional product and pilot documents."""
    return {"sources": retrieve(query, limit)}

@mcp.tool()
def create_delivery_task(proposal_id: str) -> dict[str, Any]:
    """Create exactly one task for an explicitly reviewed proposal; reject unapproved IDs."""
    return create_task(proposal_id)

if __name__ == "__main__":
    mcp.run(transport="stdio")

