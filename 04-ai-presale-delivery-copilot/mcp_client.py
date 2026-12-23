"""The REST adapter discovers tools and calls the real MCP process over stdio."""
import asyncio
import os
from pathlib import Path
import sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from store import db_path

async def invoke(name: str, arguments: dict) -> tuple[dict, list[dict]]:
    server = Path(__file__).with_name("mcp_server.py").resolve()
    env = {**os.environ, "PRESALE_DB": str(db_path().resolve())}
    # MCP server does not need the OpenAI API key.
    env.pop("OPENAI_API_KEY", None)
    params = StdioServerParameters(command=sys.executable, args=[str(server)], env=env)
    async with stdio_client(params) as streams, ClientSession(*streams) as session:
        await asyncio.wait_for(session.initialize(), 20)
        tools = (await asyncio.wait_for(session.list_tools(), 15)).tools
        names = [t.name for t in tools]
        if name not in names:
            raise RuntimeError("Инструмент MCP не обнаружен")
        result = await asyncio.wait_for(session.call_tool(name, arguments), 25)
    # Raise tool errors outside SDK task-group contexts to preserve exception types.
    if result.isError:
        raise ValueError(result.content[0].text if result.content else "MCP error")
    data = result.structuredContent
    if not isinstance(data, dict):
        raise RuntimeError("Не получен структурированный результат MCP")
    return data, [{"method": "tools/list", "tools": names}, {"method": "tools/call", "name": name, "arguments": arguments}]

