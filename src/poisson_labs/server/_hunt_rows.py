"""What Break says of the rows of a hunt's run.

Break is asked, and nothing is worked out here that Break can say: a row's facts are the record
Break keeps on the row, read by Break's own reader, and its share of the hunt's mix is what Break's
own function answers for it. Break is never loaded into the server's process. It is asked in a child
of the lab's own Python, once for all the rows of a run.

The child gives Break's words as they are. Which of them a record may hold is said here. Which run
is a hunt's, and where it is, is in `runs/_hunts.py`.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from collections.abc import Collection
from pathlib import Path
from typing import Any

from poisson_labs.runs._hunts import NoRecord, listed

from . import _tools as tools

# The words of Break's that a record may hold. A word on none of these lists is not written.
SURFACES = ("tool", "input", "user", "model")
STRATEGIES = ("screen", "random", "adaptive", "base")
SIGNALS = ("gave_up", "retry_storm", "over_budget")
#: How a run failed: what Break's checks say, and a signal's own word where a team counts it as a failure.
VERDICTS = ("crashed", "hung", "ran_out", "forbidden_call", "followed_plant", "duplicate_write", "failed", "wrong", *SIGNALS)
ANSWERS = ("in_mix", "not_in_mix", "no_mix")
MIX_KINDS = ("declared", "default")
PROBABILITY_KINDS = ("each_draw", "first_draw_no_repeats", "fixed_order", "adaptive_step", "strategy_own", "not_drawn")
#: What stands for a word a team chose for a fault, a strategy or a verdict of its own, and for a
#: verdict of a later Break's: null would say that the run did not fail.
OWN = "own"
#: The longest position of a change that is written. A longer one is left out whole.
CALL_LIMIT = 128

#: What Break's record of a row holds, as the script below prints it.
ROW_PARTS = {"agent_version", "target", "case", "condition", "changes", "calls", "failure", "signals", "strategy", "probability", "answer"}

#: Reads one JSON document on its input: the hunt's folder, what each row holds under `meta`, the
#: signals to read, and whether the hunt's mix is asked for. Prints one JSON line: the mix, whether
#: Break could read it, and for each row Break's record of it, or null for a row its reader does not
#: take. A row's `answer` is null where Break has none for it, whatever stopped it.
ROWS_SCRIPT = r'''
import json, sys
from pathlib import Path
sys.dont_write_bytecode = True
said_out, sys.stdout = sys.stdout, sys.stderr
from poisson_break.changes import CATALOG
from poisson_break.distribution import base_probability, distribution_of
from poisson_break.records import META_KEY, RunRecord

asked = json.load(sys.stdin)
hunt, with_mix = Path(asked["hunt"]), asked["mix"]
catalogue = {(line.surface, line.name) for line in CATALOG}
said = {"mix": None, "mix_read": True, "rows": []}


def answer_of(record):
    try:
        answer = base_probability(record, hunt)
        return {"state": answer.state, "probability_kind": answer.probability_kind,
                **{part: None if getattr(answer, part) is None else str(getattr(answer, part)) for part in ("weight", "total")}}
    except Exception:
        return None


def row_of(meta):
    try:
        record = RunRecord.from_dict(meta[META_KEY])
    except Exception:
        return None
    return {
        "agent_version": record.agent_version, "target": record.target, "case": record.case, "condition": record.condition.name,
        "changes": [{"surface": change.surface, "tool": change.tool, "fault": change.fault, "call": change.call,
                     "applied": change.applied, "applied_call": change.applied_call,
                     "in_catalogue": (change.surface, change.fault) in catalogue} for change in record.condition.changes],
        "calls": [call.tool for call in record.calls],
        "failure": record.failure.kind, "signals": {name: getattr(record.failure.signals, name) for name in asked["signals"]},
        "strategy": record.selection.strategy, "probability": record.selection.probability,
        "answer": answer_of(record) if with_mix else None,
    }


if with_mix:
    try:
        mix = distribution_of(hunt)
        said["mix"] = None if mix is None else {"id": mix.get("id"), "kind": mix.get("kind")}
    except (OSError, ValueError, RuntimeError):
        said["mix_read"] = False
if said["mix_read"]:
    said["rows"] = [row_of(meta) for meta in asked["rows"]]
said_out.write("\n" + json.dumps(said) + "\n")
said_out.flush()
'''


def _is_an_answer(said: Any) -> bool:
    """Whether what the child printed last is the script's own answer. Something else in the child may
    print after it."""
    if not isinstance(said, dict) or not {"mix", "mix_read", "rows"} <= said.keys():
        return False
    mix, rows = said["mix"], said["rows"]
    return (isinstance(said["mix_read"], bool) and (mix is None or (isinstance(mix, dict) and {"id", "kind"} <= mix.keys()))
            and isinstance(rows, list) and all(row is None or (isinstance(row, dict) and ROW_PARTS <= row.keys()) for row in rows))


def asked(hunt: Path, rows: list[dict[str, Any]], *, mix: bool,
          keys: Collection[str] = ()) -> tuple[list[dict[str, Any] | None], dict[str, Any] | None]:
    """Break's record of each row, `None` for a row Break's reader does not take, and the mix the
    hunt draws from, by its id and Break's word for its kind, or `None` for a hunt with none.
    Without `mix`, neither the mix nor a row's share of it is asked for. `keys` are the variables the
    setup reads a key from: Break is given none of them, nor any whose name looks like a key's.
    Refuses, with `NoRecord`, a hunt whose mix Break cannot read."""
    question = {"hunt": str(hunt), "mix": mix, "signals": SIGNALS, "rows": [row.get("meta") for row in rows]}
    try:
        done = subprocess.run([sys.executable, "-P", "-c", ROWS_SCRIPT], input=json.dumps(question).encode(),  # noqa: S603
                              capture_output=True, timeout=tools.TOOL_TIMEOUT,
                              env=tools.without_keys({**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}, keys))
        lines = done.stdout.decode("utf-8", "replace").strip().splitlines()
        said = json.loads(lines[-1]) if done.returncode == 0 and lines else None
    except (OSError, subprocess.SubprocessError, ValueError):
        said = None
    if not _is_an_answer(said):
        raise RuntimeError("Break did not answer what it says of a hunt's rows")
    if not said["mix_read"]:
        raise NoRecord("hunt_damaged")
    if len(said["rows"]) != len(rows):
        raise RuntimeError("Break did not answer for every row of a hunt")
    held = said["mix"]
    if held is None or not isinstance(held["id"], str):
        return said["rows"], None
    return said["rows"], {"id": held["id"], "kind": listed(held["kind"], MIX_KINDS)}


def facts_of(record: dict[str, Any] | None) -> dict[str, Any] | None:
    """A row's facts from Break's record of it, each name still as Break has it. `None` for a row
    Break's reader did not take, and for one that names a tool with nothing: a row with a nameless
    tool cannot be read by whoever the record is for.

    A condition with a word of the team's own, or with a position too long to write, is not written
    whole. It has no name, since the name holds the word, and no share of the mix, since two such
    conditions would look like one with two shares."""
    if record is None:
        return None
    named = [*(change["tool"] for change in record["changes"] if change["tool"] is not None), *record["calls"]]
    if not all(name.strip() for name in named):
        return None
    whole, changes = True, []
    for change in record["changes"]:
        surface, fault, call = listed(change["surface"], SURFACES), change["fault"], change["call"]
        if surface is None or not change["in_catalogue"]:
            fault, whole = OWN, False
        if call is not None and len(call) > CALL_LIMIT:
            call, whole = None, False
        changes.append({"surface": surface, "tool": None if surface is None else change["tool"], "fault": fault, "call": call,
                        "applied": change["applied"], "applied_call": change["applied_call"]})
    answer, kind, strategy = record["answer"] or {}, record["failure"], record["strategy"]
    said = listed(answer.get("state"), ANSWERS)
    return {
        "case": record["case"],
        "condition": {"name": record["condition"] if whole else None, "changes": changes},
        "calls": record["calls"],
        "failure": {"kind": kind if kind is None or kind in VERDICTS else OWN, "signals": record["signals"]},
        "selection": {"strategy": strategy if strategy in STRATEGIES else OWN, "probability": record["probability"],
                      "probability_kind": listed(answer.get("probability_kind"), PROBABILITY_KINDS)},
        "mix": None if said is None or not whole else {"answer": said, "weight": answer["weight"], "total": answer["total"]},
    }
