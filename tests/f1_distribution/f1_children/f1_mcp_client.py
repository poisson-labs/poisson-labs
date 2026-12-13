"""Start an MCP server from a coding agent's config entry and ask it one thing (F1.18).

    python f1_mcp_client.py '{"command": ..., "args": [...], "cwd": ..., "env": {...}, "ask": {...}}'

Run by the Python of the environment the wheel is installed in, with the MCP SDK the wheel
requires as the client. Prints one JSON object: the server's name and version, its tools' names,
and the structured content of one call to `downstream`.
"""

from __future__ import annotations

import json
import sys
from typing import Any

import anyio
from mcp import Client, StdioServerParameters


async def talk(spec: dict[str, Any]) -> dict[str, Any]:
    server = StdioServerParameters(
        command=spec["command"], args=spec["args"], env=spec["env"], cwd=spec["cwd"]
    )
    async with Client(server, read_timeout_seconds=60) as client:
        info = client.server_info
        tools = await client.list_tools()
        result = await client.call_tool("downstream", spec["ask"])
        return {
            "name": None if info is None else info.name,
            "version": None if info is None else info.version,
            "tools": [tool.name for tool in tools.tools],
            "structured": result.structured_content,
            "is_error": bool(result.is_error),
        }


print(json.dumps(anyio.run(talk, json.loads(sys.argv[1]))))
