"""The proposed `poisson.toml`, as text, in four blocks.

The file is `poisson.setup/2`. Every table the open harness's loader requires is written, each in
one block: `[system]`, `[entry]`, `[model]`, `[capture]`, `[[hosts]]`, `[sweep]` and the
`[depends]` tables in the first; `[[scenarios]]` and `[axes.scenario]` in the second; `[outcomes]`
and `[[rule]]` in the third; a bare `[cap]` in the fourth. Citations are written only
in the `[depends]` tables' `cited` lists and `cites` tables, as `repo:path:line`, so a line that
only moved changes nothing but a citation. Every path of those tables is from the top of the git
checkout, where the change library and the lab read it from, whatever folder of it the setup is
in; every other path of the file is from the setup's own folder.

A value the repo gives no evidence for is never written as if it were read, with the keys the
loader requires and the repo cannot answer (`[sweep]`'s `t_unit`, `horizon`, `replicates`; a host
row's `location`, `field`, `format`), which carry Poisson's provisional value and say so in a
comment.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from . import _read as reads

SCHEMA = "poisson.setup/2"
CONFIRM = "# confirm"
PROVISIONAL = "# Poisson's provisional value: not read from this repo"
#: The provider rows the reader's table of client shapes knows: the address the client calls
#: when it is given none, the variable its key is read from, and (provisional) where the key goes
#: on a request.
HOSTS = {
    "openai": {"url": "https://api.openai.com", "env": "OPENAI_API_KEY",
               "location": "header", "field": "Authorization", "format": "Bearer {key}"},
    "anthropic": {"url": "https://api.anthropic.com", "env": "ANTHROPIC_API_KEY",
                  "location": "header", "field": "x-api-key", "format": "{key}"},
}
#: A conversation's provisional values: how many turns it may take, and the simulated customer
#: that says why it ended, which the ending rules read.
HORIZON = 8
CUSTOMER_VERSION = 2
#: How many model calls an agent called as one function may make in one conversation. An agent with
#: tools makes one for each step it takes, so the limit is there to end one that goes round and round.
MODEL_CALLS = 20
_BARE = re.compile(r"^[A-Za-z0-9_-]+$")


def key(name: str) -> str:
    return name if _BARE.match(name) else json.dumps(name, ensure_ascii=False)


def value(held: Any) -> str:
    if isinstance(held, bool):
        return "true" if held else "false"
    if isinstance(held, (int, float)):
        return repr(held)
    if isinstance(held, str):
        return json.dumps(held, ensure_ascii=False)
    if isinstance(held, (list, tuple)):
        return "[" + ", ".join(value(one) for one in held) + "]"
    if isinstance(held, dict):
        return "{" + ", ".join(f"{key(k)} = {value(v)}" for k, v in held.items()) + "}"
    raise TypeError(type(held).__name__)


@dataclass
class Section:
    """One table of the file: its dotted path, whether it is a row of an array of tables, its
    key lines `(key, value, comment)`, and the block it belongs to."""

    path: str
    block: str
    array: bool = False
    lines: list[tuple[str, Any, str | None]] = field(default_factory=list)
    marker: bool = False

    @property
    def header(self) -> str:
        inner = ".".join(key(part) for part in split_path(self.path))
        head = f"[[{inner}]]" if self.array else f"[{inner}]"
        return f"{head}  {CONFIRM}" if self.marker else head

    def text(self) -> str:
        out = [self.header]
        for name, held, comment in self.lines:
            line = f"{key(name)} = {value(held)}"
            out.append(f"{line}   {comment}" if comment else line)
        return "\n".join(out) + "\n"


def split_path(path: str) -> list[str]:
    """`depends.shop-agent.cites.lookup_order` -> its parts. A part holding a dot is quoted."""
    parts, word, quoted = [], "", False
    for ch in path:
        if ch == '"':
            quoted = not quoted
        elif ch == "." and not quoted:
            parts.append(word)
            word = ""
        else:
            word += ch
    parts.append(word)
    return parts


def join_path(*parts: str) -> str:
    return ".".join(f'"{p}"' if "." in p else p for p in parts)


def citation(found: reads.Read, text: str) -> str:
    return f"{found.name}:{found.from_top(text)}"


# ---- the sections, from one read


def system_sections(found: reads.Read) -> list[Section]:
    out = [Section("system", "system", lines=[("name", found.name, None), ("id", found.name, None)])]
    out += entry_sections(found)
    model = Section("model", "system")
    if found.client is not None:
        model.lines.append(("client", found.client, None))
    if found.model is not None:
        model.lines.append(("requested", found.model, None))
    out.append(model)
    out.append(Section("capture", "system", lines=[("instrument", [found.client], None)] if found.client else []))
    providers = [p for p in dict.fromkeys([found.provider, *[p for p, _ in found.providers]]) if p in HOSTS]
    for provider in providers:
        row = HOSTS[provider]
        out.append(Section("hosts", "system", array=True, lines=[
            ("name", provider, None), ("url", row["url"], None), ("env", row["env"], None),
            ("location", row["location"], PROVISIONAL), ("field", row["field"], PROVISIONAL),
            ("format", row["format"], PROVISIONAL)]))
    sweep = Section("sweep", "system", lines=[("target_id", found.name, None)])
    if found.entries:
        sweep.lines.append(("t_unit", "turns" if found.conversation else "calls", PROVISIONAL))
    # A conversation is counted in turns, and the loader holds the two horizons equal.
    sweep.lines += [("horizon", HORIZON if found.conversation else MODEL_CALLS, PROVISIONAL), ("replicates", 1, PROVISIONAL)]
    out.append(sweep)
    out += depends_sections(found)
    return out


def entry_sections(found: reads.Read) -> list[Section]:
    """`[entry]`, and `[conversation]` for an entry that plays a conversation. The harness calls
    a call entry with the scenario's input alone, and a conversation's turn target with the
    conversation so far and the customer's message; an entry that takes neither gets no kind.
    A conversation entry has no `target`: the loader refuses one beside `[conversation]`."""
    entry = Section("entry", "system")
    one = found.entry
    if one is None:
        if found.entries and all(function.required == 1 for function in found.entries):
            entry.lines.append(("kind", "call", None))
        return [entry]
    if found.entry_kind is not None:
        entry.lines.append(("kind", found.entry_kind, None))
    if found.pythonpath:
        entry.lines.append(("pythonpath", list(found.pythonpath), None))
    if found.entry_kind == "call":
        entry.lines.append(("target", one.symbol, None))
        if found.result_kind is not None:
            entry.lines.append(("result_kind", found.result_kind, None))
    if not found.conversation:
        return [entry]
    turns = Section("conversation", "system", lines=[("turn_target", one.symbol, None), ("horizon", HORIZON, PROVISIONAL)])
    if found.model is not None:
        # One provider and one key for a first run: the customer is asked at the agent's model.
        turns.lines.append(("simuser_model", found.model, PROVISIONAL))
    turns.lines.append(("customer_version", CUSTOMER_VERSION, PROVISIONAL))
    return [entry, turns]


def depends_sections(found: reads.Read) -> list[Section]:
    """One `[depends]` table per part: the agent's own, with `paths`, `calls` and `tools`; one
    table of kind `model` for each model API the entry calls; one of kind `service` for each
    host it reaches over HTTP at a literal address. Each with `cited`."""
    if found.entry is None or found.agent_cite is None:
        return []
    services = [reads.part_name(host) for host, _ in found.services]
    calls = sorted({p for p, _ in found.providers} | set(services))
    agent = Section(join_path("depends", found.agent), "system", lines=[
        ("kind", "agent", None), ("repo", found.name, None), ("version_from", "git", None),
        ("paths", [found.from_top(one) for one in found.paths], None)])
    if calls:
        agent.lines.append(("calls", calls, None))
    if found.tools:
        agent.lines.append(("tools", [name for name, _ in found.tools], None))
    agent.lines.append(("cited", [citation(found, found.agent_cite)], None))
    out = [agent]
    for name, where in found.tools:
        out.append(Section(join_path("depends", found.agent, "cites", name), "system",
                           lines=[("dependent", [citation(found, where)], None)]))
    for provider, where in found.providers:
        out.append(Section(join_path("depends", provider), "system", lines=[
            ("kind", "model", None), ("version_from", "measurement", None), ("cited", [citation(found, where)], None)]))
    for host, where in found.services:
        out.append(Section(join_path("depends", reads.part_name(host)), "system", lines=[
            ("kind", "service", None), ("version_from", "measurement", None), ("cited", [citation(found, where)], None)]))
    return out


def scenario_sections(found: reads.Read, *, marker: bool = True) -> list[Section]:
    out = []
    ids = [s.id for s in found.scenarios] if found.scenarios is not None else []
    for scenario in found.scenarios or []:
        out.append(scenario_section(found, scenario))
    out.append(Section(join_path("axes", "scenario"), "scenarios", lines=[("type", "categorical", None), ("values", ids, None)]))
    out[0].marker = marker
    return out


def scenario_values(found: reads.Read, scenario: Any) -> list[tuple[str, Any]]:
    """What one `[[scenarios]]` table holds: the id, the input, the file the record was read
    from as the scenario's own `files`, and, for a conversation whose record holds them, what
    the simulated customer plays."""
    return [("id", scenario.id), ("input", scenario.input), ("files", [scenario.rel]),
            *(scenario.plays if found.conversation else ())]


def scenario_section(found: reads.Read, scenario: Any) -> Section:
    return Section("scenarios", "scenarios", array=True, lines=[(k, v, None) for k, v in scenario_values(found, scenario)])


def rule_sections(found: reads.Read) -> list[Section]:
    """The `[[rule]]` tables: the cited ones plain, the ones the repo gives no evidence for
    marked on each line."""
    held = found.outcomes or {}
    cited = held.get("cited_rules")
    return [Section("rule", "outcomes", array=True,
                    lines=[(k, v, PROVISIONAL if cited is not None and index >= cited else None) for k, v in rule.items()])
            for index, rule in enumerate(held.get("rules") or [])]


def outcome_sections(found: reads.Read, *, marker: bool = True) -> list[Section]:
    table = Section("outcomes", "outcomes", marker=marker)
    out = [table]
    if found.outcomes is not None:
        held = found.outcomes
        comment = PROVISIONAL if held.get("provisional") else None
        # A success the read does not know, and the default with it, are left for the person to write.
        table.lines += [(k, held[k], comment) for k in ("success", "failure", "default") if held[k] is not None]
        out += rule_sections(found)
    return out


def sections(found: reads.Read) -> list[Section]:
    return [*system_sections(found), *scenario_sections(found), *outcome_sections(found), Section("cap", "cap")]


def text(found: reads.Read) -> str:
    return f"schema = {value(SCHEMA)}\n\n" + "\n".join(s.text() for s in sections(found))


def blocks(found: reads.Read) -> list[dict[str, Any]]:
    held = sections(found)
    out = []
    for name in ("system", "scenarios", "outcomes", "cap"):
        lines = [f"schema = {value(SCHEMA)}"] if name == "system" else []
        for one in held:
            if one.block == name:
                lines += one.text().splitlines()
        out.append({"block": name, "key_lines": lines, "confirm": name in ("scenarios", "outcomes"),
                    "findings": found.blocks[name]["findings"], "not_found": found.blocks[name]["not_found"]})
    return out
