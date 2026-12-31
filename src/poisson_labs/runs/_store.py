"""The reader of Prove's store: rows become the facts of the runs file.

Rows are read only through Prove's own reader, `Store(root).read(run, trace="full")` and
`to_dict("records")`; no file inside the store is opened here. Prove is imported when a job
ends, never when this module is. A conversation is a fact when it has a scenario and its steps
were captured; what it called is the names of its tool spans, in the order first called, each
once. A conversation whose steps were not captured is left out: what it called is unknown, and
unknown is not "called nothing".
"""

from __future__ import annotations

import importlib
import re
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path
from typing import Any


class ProveMissing(Exception):
    """Prove's package cannot be imported, so its store cannot be read."""


def _reader(store: Path) -> Any:
    try:
        module = importlib.import_module("poisson_prove.store")
    except ImportError as error:
        raise ProveMissing(str(error)) from error
    return module.Store(str(store))


def rows(store: Path, run: str) -> list[dict[str, Any]]:
    """One run's conversations, as Prove's reader gives them."""
    records = _reader(store).read(run, trace="full").to_dict("records")
    return [row for row in records if isinstance(row, dict)]


def salt(store: Path, run: str) -> str | None:
    """A run's salt, through Prove's reader of its manifest."""
    held = getattr(_reader(store).manifest(run), "run_salt", None)
    return held if isinstance(held, str) and held else None


def scenario_of(row: dict[str, Any]) -> str | None:
    config = row.get("config")
    scenario = config.get("scenario") if isinstance(config, dict) else None
    return scenario if isinstance(scenario, str) and scenario else None


def spans_of(row: dict[str, Any]) -> list[dict[str, Any]] | None:
    """A conversation's stored spans in start order, or `None` when its steps were not
    captured. A captured conversation that made no span has an empty list."""
    meta = row.get("meta")
    trace = meta.get("trace") if isinstance(meta, dict) else None
    spans = trace.get("spans") if isinstance(trace, dict) else None
    if not isinstance(spans, list):
        return None
    held = [span for span in spans if isinstance(span, dict)]
    return sorted(held, key=lambda span: span.get("start_ns") if isinstance(span.get("start_ns"), int) else 0)


#: The attributes by which a tool call's span names its tool: OpenInference's, which the Agents
#: SDK's instrumentation writes on every function tool's span, and the GenAI conventions' own.
TOOL_NAMED_BY = ("tool.name", "gen_ai.tool.name")


def is_handoff(span: dict[str, Any], agents: frozenset[str] | set[str]) -> bool:
    """Whether a `tool` span is a handoff between agents and no tool call.

    The OpenAI Agents SDK's instrumentation stores a handoff as a span of kind `tool`. It is told
    from a tool call by what it carries, never by its name: no attribute that names a tool, and
    as its `input.value` the name of the agent handing off, which is an `agent` span of the same
    conversation, with the agent handed to as its `output.value`. A function tool's span carries
    `tool.name`, and its input is its arguments. `agents` is the names of the conversation's
    `agent` spans."""
    attrs = span.get("attrs")
    if span.get("kind") != "tool" or not isinstance(attrs, dict) or any(key in attrs for key in TOOL_NAMED_BY):
        return False
    handing, handed = attrs.get("input.value"), attrs.get("output.value")
    return isinstance(handing, str) and handing in agents and isinstance(handed, str) and bool(handed)


def tool_calls(spans: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """The spans of a conversation that are tool calls, in the order given. A handoff between
    agents is stored as a `tool` span and is no tool call (`is_handoff`): it is left out. The runs
    file, a row's answer and the result record all read tool calls here."""
    held = list(spans)
    agents = {span["name"] for span in held if span.get("kind") == "agent" and isinstance(span.get("name"), str)}
    return [span for span in held if span.get("kind") == "tool" and not is_handoff(span, agents)]


def tools_of(spans: Iterable[dict[str, Any]]) -> tuple[str, ...]:
    """The tools a conversation called: the names of its tool calls (`tool_calls`), in the order
    first called, each once. A name is data, taken as Prove recorded it."""
    called: list[str] = []
    for span in tool_calls(spans):
        name = span.get("name")
        if isinstance(name, str) and name and name not in called:
            called.append(name)
    return tuple(called)


def facts(store: Path, runs: Iterable[tuple[str, datetime]], make: Any) -> list[Any]:
    """The facts of the runs given as `(Prove's run id, the run's own start)`. `make` is the
    runs file's own fact type, called as `make(scenario=, at=, tools=)`. Left out: a
    conversation with no scenario, one whose steps were not captured, and one that ended for a
    reason that is not the system's (a row with no outcome)."""
    out: list[Any] = []
    for run, started in runs:
        for row in rows(store, run):
            scenario, spans = scenario_of(row), spans_of(row)
            if scenario is None or spans is None or row.get("outcome") is None:
                continue
            out.append(make(scenario=scenario, at=started, tools=tools_of(spans)))
    return out


#: The faults that leave a conversation out for a failure of a provider's: the agent's, or the
#: simulated customer's.
PROVIDER_FAULTS = ("ProviderFailed", "CustomerCallError")
#: The error of a conversation whose agent made more model calls than `[sweep] horizon` allows.
CALL_LIMIT = "CallCap"
#: The error of a conversation the spending cap refused a call.
CAP_REACHED = "CapReached"
#: The outcome of the same conversation where the setup file declares it.
CALL_CAP = "call_cap"


def left_out(found: Iterable[dict[str, Any]], side: str | None = None) -> list[str]:
    """One line for each of these conversations that a provider's failure left out, from the
    errors Prove stored for rows that ended as the harness's fault: the scenario and what
    failed. A status and an error's type are said; what a provider wrote in its answer is not.

    Each line ends by naming its conversation, in brackets after the reason: the side when the
    job has sides and `side` is given, the row's replicate and its seed, as
    "(base side, replicate 3, seed 7)". A part the row does not hold is left out, and a row
    that holds none has no brackets. The words before the brackets are unchanged, so a reader
    of "A conversation of <scenario> was left out: <reason>." still reads the line."""
    lines: list[str] = []
    for row in found:
        error = row.get("error")
        if row.get("outcome") is not None or not isinstance(error, str) or not error.startswith(PROVIDER_FAULTS):
            continue
        reason = " ".join(error.split(": ", 1)[-1].split())
        answered = re.match(r"(.*? was answered \d{3})\b", reason)
        reason = (answered.group(1) if answered else reason)[:300].rstrip(".")
        scenario = scenario_of(row)
        which = [] if side is None else [f"{side} side"]
        replicate, seed = row.get("replicate_index"), row.get("seed")
        if isinstance(replicate, int) and not isinstance(replicate, bool):
            which.append(f"replicate {replicate}")
        if isinstance(seed, int) and not isinstance(seed, bool):
            which.append(f"seed {seed}")
        named = f" ({', '.join(which)})" if which else ""
        lines.append(f"A conversation{'' if scenario is None else ' of ' + scenario} was left out: {reason}{named}.")
    return lines


def call_limit(row: dict[str, Any]) -> int | None:
    """The limit on an agent's model calls (`[sweep] horizon`) that this conversation was stopped
    at, or `None` for one that was not. Such a conversation ends in the outcome `call_cap` where
    the setup file declares one, and in the system's own error otherwise. One that a rule of the
    file gave that outcome was not stopped."""
    meta = row.get("meta")
    lab = meta.get("lab") if isinstance(meta, dict) else None
    held = lab if isinstance(lab, dict) else {}
    error = held.get("error")
    stopped = (isinstance(error, dict) and error.get("type") == CALL_LIMIT) or (row.get("outcome") == CALL_CAP and held.get("rule") is None)
    limit = row.get("horizon")
    if not stopped or isinstance(limit, bool) or not isinstance(limit, (int, float)):
        return None
    return int(limit)


def cut_off(row: dict[str, Any]) -> dict[str, Any] | None:
    """How a conversation was cut off, by its row, in the words its line in a job's
    `conversations.jsonl` says it (`how`, and the `limit` it was stopped at), or `None` for one
    that was not: for a line written before lines said so themselves."""
    limit = call_limit(row)
    if limit is not None:
        return {"how": "call_limit", "limit": limit}
    error = row.get("error")
    return {"how": "cap"} if row.get("outcome") is None and isinstance(error, str) and error.startswith(CAP_REACHED) else None


def bears_out(line: dict[str, Any], cut: Any) -> bool:
    """Whether a line that says nothing of a cut can be of a conversation its row says was cut
    off so: one stopped at the limit made that many of the agent's calls, and its line has them."""
    if not isinstance(cut, dict):
        return False
    calls = line.get("calls")
    made = sum(1 for call in calls if isinstance(call, dict) and call.get("namespace") == "agent") if isinstance(calls, list) else 0
    return cut.get("how") != "call_limit" or made >= cut["limit"]


def ends_so(cut: Any, setup: Any) -> bool:
    """Whether a conversation cut off like this still ended as its setup file says one may: at
    the limit on the agent's model calls, where the file lists `call_cap` among its outcomes and
    its limit is no higher now. A conversation the cap or a stop cut off never did."""
    if not isinstance(cut, dict) or not isinstance(setup, dict) or cut.get("how") != "call_limit":
        return False
    outcomes, sweep = setup.get("outcomes"), setup.get("sweep")
    declared = [one for held in (outcomes.values() if isinstance(outcomes, dict) else ()) if isinstance(held, list) for one in held]
    limit, now = cut.get("limit"), sweep.get("horizon") if isinstance(sweep, dict) else None
    return CALL_CAP in declared and isinstance(limit, int) and isinstance(now, int) and now <= limit


def refused_hosts(found: Iterable[dict[str, Any]]) -> list[str]:
    """The hosts the network guard refused in these conversations, read from the errors Prove
    stored for rows that ended as the harness's fault. Each is a host's name or address, as
    data."""
    hosts: list[str] = []
    for row in found:
        error = row.get("error")
        if row.get("outcome") is not None or not isinstance(error, str) or not error.startswith("NetworkEscape"):
            continue
        for host in re.findall(r"(?<![\w.\-])((?:\d{1,3}\.){3}\d{1,3}|\[[0-9A-Fa-f:]+\]|[A-Za-z0-9](?:[A-Za-z0-9\-]*[A-Za-z0-9])?(?:\.[A-Za-z0-9\-]+)+)(?=[:\s;,'\")]|$)", error):
            if host not in hosts:
                hosts.append(host)
    return hosts
