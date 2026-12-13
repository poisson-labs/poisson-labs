"""What the reader finds in the repo's data files, read as data.

Scenarios are records that each hold an `id` and an `input`, in JSON, JSON lines, YAML or TOML,
under a folder named `scenarios`, `evals`, `tests/scenarios` or `examples`. A record may name the
repo's own simulated customer in a `customer` field (`"module:function"`), read as data.
`.env` files are read for their variable names alone: the right-hand side of a line is never
kept.
"""

from __future__ import annotations

import json
import re
import tomllib
from dataclasses import dataclass
from typing import Any

FOLDERS = ("tests/scenarios", "scenarios", "evals", "examples")
_ENV_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


@dataclass(frozen=True)
class Scenario:
    id: str
    input: Any
    rel: str
    line: int
    customer: str | None
    #: What a conversation's simulated customer plays, as the record holds it: `persona` and
    #: `goal` only when the record holds both, each as text, and with them its `facts` (a table)
    #: and `steps` (a list of text) when it holds those. Never made up.
    plays: tuple[tuple[str, Any], ...] = ()


def folder_of(rel: str) -> str | None:
    """The scenario folder a data file is under, or `None`."""
    for name in FOLDERS:
        if rel.startswith(name + "/"):
            return name
    return None


def _record(held: Any) -> tuple[str, Any, str | None] | None:
    if not isinstance(held, dict):
        return None
    ident, given = held.get("id"), held.get("input")
    if not isinstance(ident, str) or not ident or not isinstance(given, (str, dict)):
        return None
    customer = held.get("customer")
    return ident, given, customer if isinstance(customer, str) and customer else None


def _plays(held: Any) -> tuple[tuple[str, Any], ...]:
    if not isinstance(held, dict):
        return ()
    persona, goal = held.get("persona"), held.get("goal")
    if not (isinstance(persona, str) and persona and isinstance(goal, str) and goal):
        return ()
    out: list[tuple[str, Any]] = [("persona", persona), ("goal", goal)]
    facts, steps = held.get("facts"), held.get("steps")
    if isinstance(facts, dict) and facts and _plain(facts):
        out.append(("facts", facts))
    if isinstance(steps, list) and steps and all(isinstance(step, str) for step in steps):
        out.append(("steps", list(steps)))
    return tuple(out)


def _plain(value: Any) -> bool:
    """Whether a value is one the setup file can hold as written: text, numbers, true and false,
    and lists and tables of them."""
    if isinstance(value, dict):
        return all(isinstance(key, str) and _plain(held) for key, held in value.items())
    if isinstance(value, list):
        return all(_plain(held) for held in value)
    return isinstance(value, (str, int, float, bool))


def _line_of(lines: list[str], ident: str, after: int) -> int:
    """The first line at or after `after` that names this id."""
    quoted = (json.dumps(ident), repr(ident), ident)
    for number in range(after, len(lines) + 1):
        line = lines[number - 1]
        if "id" in line and any(q in line for q in quoted):
            return number
    return max(after, 1)


def _jsonl(text: str) -> list[tuple[Any, int]]:
    out = []
    for number, line in enumerate(text.splitlines(), start=1):
        if line.strip():
            try:
                out.append((json.loads(line), number))
            except ValueError:
                continue
    return out


def _listed(held: Any) -> list[Any]:
    if isinstance(held, list):
        return held
    if isinstance(held, dict):
        for key in ("scenarios", "cases", "examples"):
            if isinstance(held.get(key), list):
                return held[key]
        return [held]
    return []


def _placed(lines: list[str], records: list[Any]) -> list[tuple[Any, int]]:
    out, at = [], 1
    for held in records:
        found = _record(held)
        if found is None:
            continue
        line = _line_of(lines, found[0], at)
        out.append((held, line))
        at = line + 1
    return out


def _yaml(text: str) -> list[Any]:
    """The one form of YAML the reader takes: a list of mappings of plain scalars, at the top or
    under one key (`scenarios:`). Anything else gives nothing."""
    items: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    indent: int | None = None
    for raw in text.splitlines():
        line = raw.split(" #", 1)[0].rstrip()
        if not line.strip() or line.lstrip().startswith("#") or line.strip() == "---":
            continue
        stripped = line.lstrip()
        here = len(line) - len(stripped)
        if stripped.endswith(":") and current is None and not stripped.startswith("- "):
            continue
        if stripped.startswith("- "):
            current = {}
            items.append(current)
            indent = here
            stripped = stripped[2:]
        elif current is None or indent is None or here <= indent:
            return []
        key, colon, value = stripped.partition(":")
        if not colon:
            return []
        current[key.strip()] = _scalar(value.strip())
    return items


def _scalar(value: str) -> Any:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1] if value[0] == "'" else _unquoted(value)
    return value


def _unquoted(value: str) -> str:
    try:
        held = json.loads(value)
    except ValueError:
        return value[1:-1]
    return held if isinstance(held, str) else value[1:-1]


def scenarios(rel: str, text: str) -> list[Scenario]:
    lines = text.splitlines()
    kind = rel.rsplit(".", 1)[-1].lower()
    if kind == "jsonl":
        placed = _jsonl(text)
    elif kind == "json":
        try:
            placed = _placed(lines, _listed(json.loads(text)))
        except ValueError:
            return []
    elif kind == "toml":
        try:
            held = tomllib.loads(text)
        except tomllib.TOMLDecodeError:
            return []
        records: list[Any] = []
        for value in held.values():
            if isinstance(value, list) and all(isinstance(v, dict) for v in value):
                records += value
        placed = _placed(lines, records)
    elif kind in ("yaml", "yml"):
        placed = _placed(lines, _yaml(text))
    else:
        return []
    out = []
    for held, line in placed:
        found = _record(held)
        if found is not None:
            out.append(Scenario(found[0], found[1], rel, line, found[2], _plays(held)))
    return out


def env_names(text: str) -> list[str]:
    """The variable names a `.env` file sets. Each line is cut at its `=` and only the left side
    is looked at."""
    names = []
    for line in text.splitlines():
        left = line.split("=", 1)[0].strip() if "=" in line else ""
        if left.startswith("export "):
            left = left[len("export "):].strip()
        if left and not left.startswith("#") and _ENV_NAME.match(left):
            names.append(left)
    return names
