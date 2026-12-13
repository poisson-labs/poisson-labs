"""The scripted coding agent of the journeys: an MCP client over stdio that starts the server
from its config entry, as a coding agent does, and holds one session for the whole journey.

    python jn_agent.py '{"command": ..., "args": [...], "cwd": ..., "env": {...}, "name": ...}'

Run by the Python of the journey's environment, with the MCP SDK the lab requires as the client.
It prints one JSON line when ready (`{"ready": true, "tools": [...]}`), then reads one JSON line a
call from its input (`{"tool": ..., "args": {...}}`) and prints one JSON line a result: the result
document (the structured content), the text block, and whether it was an error.
"""

from __future__ import annotations

import json
import sys
from typing import Any

import anyio
from mcp import Client, StdioServerParameters, types


def say(doc: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(doc) + "\n")
    sys.stdout.flush()


async def talk(spec: dict[str, Any]) -> None:
    server = StdioServerParameters(command=spec["command"], args=spec["args"], env=spec["env"], cwd=spec["cwd"])
    info = types.Implementation(name=spec["name"], version="1.0")
    async with Client(server, read_timeout_seconds=300, client_info=info) as client:
        tools = await client.list_tools()
        say({"ready": True, "tools": [tool.name for tool in tools.tools]})
        while True:
            line = await anyio.to_thread.run_sync(sys.stdin.readline)
            if not line:
                return
            ask = json.loads(line)
            try:
                result = await client.call_tool(ask["tool"], ask.get("args") or {})
            except Exception as error:  # noqa: BLE001 - said, and the journey's step fails on it
                say({"error": f"{type(error).__name__}: {error}"})
                continue
            text = next((block.text for block in result.content if getattr(block, "type", None) == "text"), None)
            say({"doc": result.structured_content, "text": text, "is_error": bool(result.is_error)})


anyio.run(talk, json.loads(sys.argv[1]))
