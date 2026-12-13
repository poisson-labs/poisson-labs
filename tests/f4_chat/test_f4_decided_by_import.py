"""The import of a check's result file (O42, `poisson open`) carries the client's `decided_by()`
with no name, as a team container's calls do: a person decides to open the file.

`tests/f4_chat/test_f4_decided_by_writes.py` reads every call a person decides outside `server/`
and `github/`. `poisson open` lives in `github/`, beside the workflow's own calls, so its one O42
post is read here, by the same rule: the body is `lab.decided_by()`, or a mapping that spreads it,
and the call names no person.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

from test_f4_decided_by_writes import route_of

OPEN = Path(__file__).resolve().parents[2] / "src" / "poisson_labs" / "github" / "_open.py"
IMPORTS = re.compile(r"^/imports$")


def imports_posts() -> list[ast.Call]:
    tree = ast.parse(OPEN.read_text(encoding="utf-8"))
    return [node for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "post" and node.args
            and (route := route_of(node.args[0])) is not None and IMPORTS.match(route)]


def spread_decided_by(body: ast.expr | None) -> ast.Call | None:
    """The `decided_by(...)` call a body is, or spreads; `None` when it has none."""
    def is_call(node: ast.AST) -> bool:
        return isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "decided_by"

    if body is not None and is_call(body):
        return body  # type: ignore[return-value]
    if isinstance(body, ast.Dict):
        return next((value for key, value in zip(body.keys, body.values, strict=True) if key is None and is_call(value)), None)  # type: ignore[return-value]
    return None


def test_poisson_open_posts_the_import_once() -> None:
    assert len(imports_posts()) == 1, "poisson open no longer posts O42 once"


def test_the_import_carries_decided_by_with_no_name() -> None:
    (post,) = imports_posts()
    call = spread_decided_by(post.args[1] if len(post.args) > 1 else None)
    assert call is not None, f"_open.py:{post.lineno} sends O42 with no decided_by()"
    assert not call.args and not call.keywords, f"_open.py:{post.lineno} names a person in decided_by()"
