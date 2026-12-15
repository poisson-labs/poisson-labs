"""Every tool the MCP server lists is named where a person reads: the README's list of what a
coding agent can ask, `poisson --help` and `poisson mcp install --help`.

The server's own list is read from a real `poisson mcp` over stdio, with the MCP SDK's client, so
a tool added to the server and not to the README fails here, and so does a README line for a tool
the server does not serve.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
README = REPO / "README.md"
HEADING = "## What your coding agent can ask"
LINE = re.compile(r"^- `([a-z_]+)`: (\S.*)$")


def served(tmp_path: Path) -> list[str]:
    """The names a real `poisson mcp` lists, in its own order, asked in a folder of no system."""
    import anyio
    from mcp import Client, StdioServerParameters

    import poisson_labs

    home = tmp_path / "home"
    home.mkdir()
    env = {"PATH": os.environ.get("PATH", ""), "HOME": str(home), "POISSON_LAB_HOME": str(home / "lab"),
           "PYTHONPATH": os.pathsep.join([str(Path(poisson_labs.__file__).resolve().parents[1]), *[p for p in sys.path if p]])}
    server = StdioServerParameters(command=sys.executable, args=["-m", "poisson_labs", "mcp", "--dir", str(tmp_path)], env=env,
                                   cwd=str(tmp_path))

    async def ask() -> list[str]:
        async with Client(server, read_timeout_seconds=60) as client:
            return [tool.name for tool in (await client.list_tools()).tools]

    return anyio.run(ask)


def readme_list() -> list[tuple[str, str]]:
    """The README's list: each line's tool name and what it says of it."""
    lines = README.read_text(encoding="utf-8").splitlines()
    assert HEADING in lines, f"the README has no section {HEADING!r}"
    found: list[tuple[str, str]] = []
    for line in lines[lines.index(HEADING) + 1:]:
        if line.startswith("## "):
            break
        if line.startswith("- "):
            held = LINE.fullmatch(line)
            assert held is not None, f"a line of the list is not `- `name`: what it answers`: {line!r}"
            found.append((held.group(1), held.group(2)))
    return found


def help_of(*words: str) -> str:
    import poisson_labs

    done = subprocess.run([sys.executable, "-m", "poisson_labs", *words, "--help"], capture_output=True, text=True, timeout=60, check=False,
                          env={**os.environ, "PYTHONPATH": str(Path(poisson_labs.__file__).resolve().parents[1])})
    assert done.returncode == 0, done.stderr
    return done.stdout


def test_the_readme_lists_every_tool_the_server_serves_one_line_each(tmp_path: Path) -> None:
    """The README's list holds one line for each tool the server lists, in the server's order,
    and no line for anything else. Each line says something of its tool."""
    tools = served(tmp_path)
    listed = readme_list()
    assert len(tools) == len(set(tools)) and "downstream" in tools, tools
    assert [name for name, _ in listed] == tools, f"the README lists {[name for name, _ in listed]}; the server serves {tools}"
    assert all(len(said.split()) >= 4 for _, said in listed), listed


def test_the_servers_own_list_of_names_is_what_it_serves(tmp_path: Path) -> None:
    """`mcp_server.tool_names()` is the list the server answers `tools/list` with."""
    from poisson_labs import mcp_server

    assert list(mcp_server.tool_names()) == served(tmp_path)


def test_the_helps_name_every_tool() -> None:
    """`poisson --help` and `poisson mcp install --help` name each tool the server serves, and
    neither calls them one tool."""
    from poisson_labs import mcp_server

    for text in (help_of(), help_of("mcp", "install")):
        flat = " ".join(text.split())
        words = set(re.findall(r"[a-z_]+", flat))
        assert set(mcp_server.tool_names()) <= words, sorted(set(mcp_server.tool_names()) - words)
        assert "the downstream tool to" not in flat and "adds the downstream tool" not in flat.lower(), text


def test_the_readme_says_both_ways_a_run_starts() -> None:
    """The README's sentence on what starts a run names both ways: a `y` typed at a plan in a
    terminal, and Start on the plan's page in the dashboard. It no longer says a typed `y` is
    the only one."""
    flat = " ".join(README.read_text(encoding="utf-8").split())
    assert "A run starts only when you type `y`" not in flat
    held = re.search(r"A run starts in one of two ways[^.]*\.", flat)
    assert held is not None, "the README does not say how a run starts"
    assert "`y`" in held.group(0) and "Start" in held.group(0) and "dashboard" in held.group(0), held.group(0)
