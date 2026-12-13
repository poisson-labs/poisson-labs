"""Every call a person decides, made by the chat or the commands, carries the client's
`decided_by()` fields, so a team container gets `by` with no name and a laptop is as it was.

The calls a person decides, of those the chat and the commands make: writing the setup file
(`PUT /systems/{system}/setup`), accepting or skipping a setup change
(`POST .../setup/changes/{change}/accept|skip`), writing the send setting
(`PUT /systems/{system}/send`), starting a plan (`POST /plans/{plan}/start`) and stopping a job
(`POST /jobs/{job}/stop`). The source of the package is read for each call to the server's
client whose route is one of these, and its body must be `lab.decided_by(...)` or a mapping that
spreads it.

Two folders are not read: `server/`, the server itself, and `github/`, whose calls are the
workflow's on a team's runner, made as the `action` client and recorded as no person.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src" / "poisson_labs"
LEFT_OUT = ("server", "github")

#: A route a person decides, by its method, as the source writes its path.
DECIDED: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("put", re.compile(r"/systems/.+/setup$")),
    ("post", re.compile(r"/systems/.+/setup/changes/.+/(?:accept|skip)$")),
    ("put", re.compile(r"/systems/.+/send$")),
    ("post", re.compile(r"/plans/.+/start$")),
    ("post", re.compile(r"/jobs/.+/stop$")),
)


def route_of(node: ast.expr) -> str | None:
    """A path as the source writes it: a string, or an f-string with each field as `{}`."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(part.value if isinstance(part, ast.Constant) else "{}" for part in node.values)
    return None


def carries_decided_by(body: ast.expr | None) -> bool:
    def is_call(node: ast.AST) -> bool:
        return isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "decided_by"

    if body is None:
        return False
    if is_call(body):
        return True
    return isinstance(body, ast.Dict) and any(key is None and is_call(value) for key, value in zip(body.keys, body.values, strict=True))


def decided_calls() -> list[tuple[str, int, str, ast.Call]]:
    found = []
    for path in sorted(SRC.rglob("*.py")):
        parts = path.relative_to(SRC).parts
        if len(parts) > 1 and parts[0] in LEFT_OUT:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ("post", "put") and node.args):
                continue
            route = route_of(node.args[0])
            if route is None:
                continue
            if any(node.func.attr == method and pattern.search(route) for method, pattern in DECIDED):
                found.append((str(path.relative_to(SRC)), node.lineno, route, node))
    return found


def test_every_call_a_person_decides_carries_decided_by() -> None:
    wrong = [f"{file}:{line} {route}" for file, line, route, call in decided_calls()
             if not carries_decided_by(call.args[1] if len(call.args) > 1 else None)]
    assert wrong == [], "these send no decided_by(): " + "; ".join(wrong)


def test_the_setup_writes_the_chat_and_the_commands_make_are_among_them() -> None:
    """The search finds what it is for: the setup file's writes, the accept and skip of a change,
    the send setting and the plan's start, each where the package makes it today."""
    seen = {(file, route) for file, _, route, _ in decided_calls()}
    files = {file for file, _ in seen}
    assert {"setup_cli.py", "chat/_session.py", "look.py"} <= files, seen
    routes = {route for _, route in seen}
    assert any(route.endswith("/accept") for route in routes) and any(route.endswith("/skip") for route in routes), routes
    assert any(route.endswith("/send") for route in routes), routes
    assert sum(1 for file, route in seen if file == "setup_cli.py" and route.endswith("/setup")) >= 1, seen
