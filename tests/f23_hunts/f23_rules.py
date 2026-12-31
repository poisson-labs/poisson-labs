"""What a hunt's record must hold, worked out here from Break's and Prove's own files by rules
written apart from the lab's code.

Break is asked and nothing is guessed: a row's facts are the record Break keeps on that row, read by
Break's own reader, and its share of the mix is the answer of Break's own function for that row.
The names and ids are made here a second time, from Prove's id for the run and the time its manifest
was made.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import math
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from local_server import _base32, derived_id

#: The words a short list holds, as the record may write them.
STAGES = ("control", "search", "shrink", "confirm", "reference", "recheck", "rate")
KINDS = ("each_draw", "first_draw_no_repeats", "fixed_order", "adaptive_step", "strategy_own", "not_drawn")
ANSWERS = ("in_mix", "not_in_mix", "no_mix")
STRATEGIES = ("screen", "random", "adaptive", "base")
SIGNALS = ("gave_up", "retry_storm", "over_budget")
#: The longest position of a change that is written whole.
CALL_LIMIT = 128
#: What a hunt's record names as outcomes, whatever the setup file says.
OUTCOMES = {"success": "ok", "failure": ["failed"], "default": None}
DECLARED = ["ok", "failed"]
NOT_CAPTURED = {"reason": "not_captured", "found": None}
UNKNOWN = "unknown"
#: The keys of each part, and no other.
ROW_KEYS = {"row", "config_hash", "config", "replicate_index", "seed", "outcome", "t", "horizon", "tools_called", "span_kinds", "rule",
            "error_type", "cost_usd", "calls", "tokens", "condition", "failure", "selection", "mix"}
CHANGE_KEYS = {"surface", "tool", "fault", "call", "applied", "applied_call"}
#: The two refusals, each with the one sentence it is said in.
HUNT_SETTING = ("hunt_setting", "This hunt varies one of the agent's settings, and a setting's value can be a prompt. "
                                "The lab makes no record of such a hunt.")
HUNT_DAMAGED = ("hunt_damaged", "A file of this hunt is missing or cannot be read, or one of its runs is there twice. "
                                "The lab makes no record of it.")
CUT_SHORT_LINE = "This version of Break does not record whether a command on a hunt was cut short. The command's exit code says it."


def install_of(home: Path) -> str:
    return (home / "install").read_text(encoding="utf-8").strip()


def own_of(prove_id: str, created_at: str) -> str:
    """What a hunt's run is known by: Prove's id for the run, a line break, and the time its manifest
    was made, as the manifest writes it."""
    return hashlib.sha256(f"{prove_id}\n{created_at}".encode("utf-8")).hexdigest()


def keyed(text: str, key: str) -> str:
    return hmac.new(key.encode("utf-8"), text.encode("utf-8"), hashlib.sha256).hexdigest()


def keyed_id(plain: str, key: str) -> str:
    """An id of the same form, made from the plain one under the key."""
    digest = hmac.new(key.encode("utf-8"), plain.encode("utf-8"), hashlib.sha256).digest()
    return f"{plain.partition('_')[0]}_{_base32(int.from_bytes(digest[:16], 'big'))}"


def utc_seconds(written: str) -> str:
    """A manifest's time as a record writes a time: UTC, to the second."""
    at = datetime.fromisoformat(written.replace("Z", "+00:00")).astimezone(timezone.utc)
    return at.strftime("%Y-%m-%dT%H:%M:%SZ")


def breaks_record(row: dict[str, Any]) -> Any:
    """Break's record on a row, read by Break's own reader; `None` for a row it does not take."""
    from poisson_break.records import RunRecord

    meta = row.get("meta")
    held = meta.get("poisson_break") if isinstance(meta, dict) else None
    try:
        return RunRecord.from_dict(held)
    except Exception:  # noqa: BLE001 - whatever Break's reader refuses is a row it does not take
        return None


@dataclass(frozen=True)
class Run:
    """One run of a hunt's store: Prove's id for it, its manifest, and its rows in the order Prove's
    reader gives them."""

    hunt: Path
    prove_id: str
    manifest: dict[str, Any]
    rows: list[dict[str, Any]] = field(compare=False)
    system: str = ""
    install: str = ""

    @property
    def stage(self) -> Any:
        return (self.manifest.get("environment") or {}).get("stage")

    @property
    def own(self) -> str:
        return own_of(self.prove_id, self.manifest["created_at"])

    @property
    def name(self) -> str:
        return f"{self.system}-hunt-{self.own[:12]}"

    @property
    def id(self) -> str:
        return derived_id(self.install, "run", self.own)

    @property
    def record_id(self) -> str:
        return derived_id(self.install, "res", self.id)

    def row_id(self, row: dict[str, Any]) -> str:
        return derived_id(self.install, "row", f"{self.own}/{row['config_hash']}/{row['replicate_index']}")

    def named(self, system: str) -> "Run":
        return Run(self.hunt, self.prove_id, self.manifest, self.rows, system, self.install)


def runs_of(hunt: Path, system: str, install: str) -> list[Run]:
    """Every run of a hunt's store that Prove's own reader lists, with its manifest and its rows."""
    from poisson_prove.store import Store

    store = Store(hunt / "store")
    found = []
    for path in sorted((hunt / "store").iterdir()):
        if not (path / "manifest.json").is_file():
            continue
        manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
        rows = store.read(path.name).to_dict("records") if any((path / "episodes").glob("*.parquet")) else []
        found.append(Run(hunt, path.name, manifest, rows, system, install))
    return found


def number(value: Any) -> Any:
    """A number as a record holds one: `None` where it is no number that can be written."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or (isinstance(value, float) and not math.isfinite(value)):
        return None
    return value


def own_fault(surface: str, word: str) -> bool:
    """Whether a fault's word is the team's own: Break's own catalogue does not hold it on that surface."""
    from poisson_break.changes import CATALOG

    return not any(line.surface == surface and line.name == word for line in CATALOG)


def condition_of(record: Any, tool: Any = str) -> tuple[dict[str, Any], bool]:
    """A row's condition as the record writes it, and whether it is written whole."""
    whole = True
    changes = []
    for change in record.condition.changes:
        fault = change.fault
        if own_fault(change.surface, fault):
            fault, whole = "own", False
        call = change.call
        if call is not None and len(call) > CALL_LIMIT:
            call, whole = None, False
        changes.append({"surface": change.surface, "tool": None if change.tool is None else tool(change.tool), "fault": fault, "call": call,
                        "applied": change.applied, "applied_call": change.applied_call})
    return {"name": record.condition.name if whole else None, "changes": changes}, whole


def expected_row(run: Run, row: dict[str, Any], *, key: str | None = None) -> dict[str, Any]:
    """One row of a hunt's record, by the rules. With `key`, as it stands under keyed tool names."""
    from poisson_break.distribution import base_probability

    def tool(name: str) -> str:
        return name if key is None else keyed(name, key)

    plain = run.row_id(row)
    said = {
        "row": plain if key is None else keyed_id(plain, key),
        "config_hash": row["config_hash"] if key is None else keyed(row["config_hash"], key),
        "replicate_index": row["replicate_index"], "seed": row["seed"] if key is None else None,
        "outcome": row["outcome"] if isinstance(row["outcome"], str) else None, "t": number(row["t"]), "horizon": number(row["horizon"]),
        "span_kinds": None, "rule": None, "error_type": None, "cost_usd": None, "tokens": None,
    }
    record = breaks_record(row)
    if record is None:
        return {**said, "config": None, "tools_called": None, "calls": None, "condition": None, "failure": None, "selection": None, "mix": None}
    condition, whole = condition_of(record, tool)
    if key is not None:
        condition["name"] = None
    answer = base_probability(record, run.hunt)
    kind = record.failure.kind
    strategy = record.selection.strategy
    said.update({
        "config": {"scenario": record.case},
        "tools_called": [tool(call.tool) for call in record.calls],
        "calls": [{"tool": tool(call.tool), "status": UNKNOWN, "duration_bucket": UNKNOWN} for call in record.calls],
        "condition": condition,
        "failure": {"kind": "own" if isinstance(kind, str) and kind.startswith("own:") else kind,
                    "signals": {name: getattr(record.failure.signals, name) for name in SIGNALS}},
        "selection": {"strategy": strategy if strategy in STRATEGIES else "own", "probability": record.selection.probability,
                      "probability_kind": answer.probability_kind},
        "mix": None if not whole else {"answer": answer.state, "weight": None if answer.weight is None else str(answer.weight),
                                       "total": None if answer.total is None else str(answer.total)},
    })
    return said


def expected_rows(run: Run, *, key: str | None = None) -> list[dict[str, Any]]:
    """A run's rows as its record holds them: in Prove's order under clear names, and in the order of
    their keyed ids under keyed ones."""
    rows = [expected_row(run, row, key=key) for row in run.rows]
    return rows if key is None else sorted(rows, key=lambda row: row["row"])


def agreed(run: Run, fact: str) -> Any:
    """What every row's record of Break's says of the run, or `None` where two say different things or
    one says nothing."""
    held = [getattr(breaks_record(row), fact, None) for row in run.rows]
    return held[0] if held and held[0] is not None and all(one == held[0] for one in held) else None


def expected_mix(run: Run, *, key: str | None = None) -> dict[str, Any] | None:
    """The mix a hunt drew from, by its id and Break's word for its kind, or `None` for a hunt with none."""
    from poisson_break.distribution import distribution_of

    held = distribution_of(run.hunt)
    if held is None:
        return None
    return {"id": held["id"] if key is None else keyed(held["id"], key), "kind": held["kind"]}


def expected_run(run: Run, *, key: str | None = None, instrument: Any = ("openai",)) -> dict[str, Any]:
    """One run of a hunt, as its record holds it."""
    rows = expected_rows(run, key=key)
    counted = sum(1 for row in rows if row["outcome"] is not None)
    return {
        "name": run.name, "role": None, "mode": None, "model": None, "pinned_date": None, "started_by": None,
        "agent_version": agreed(run, "agent_version"),
        "hunt": {"stage": run.stage if run.stage in STAGES else None, "target": agreed(run, "target"), "mix": expected_mix(run, key=key)},
        "manifest": {"t_unit": run.manifest.get("t_unit"), "status": run.manifest.get("status"), "poisson_prove_version": None, "axis_types": None,
                     "declared": {"outcomes": list(DECLARED), "steps": [], "gates": []}},
        "tally": {"rows": len(rows), "with_outcome": counted, "no_outcome": len(rows) - counted, "timed_out": 0, "infra": 0, "other": 0},
        "capture": {"active": False, "reason": None, "instrument": list(instrument), "instrumented": None},
        "rows": rows, "where": None, "where_not_read": dict(NOT_CAPTURED),
    }


def same_tally(said: Any, expected: dict[str, int]) -> bool:
    """A tally is its six counts. Rows, and how many have an outcome, are counted from the rows; how
    a row with none is told apart is Prove's own to say."""
    if not isinstance(said, dict) or set(said) != set(expected):
        return False
    if any(isinstance(value, bool) or not isinstance(value, int) or value < 0 for value in said.values()):
        return False
    if expected["no_outcome"] == 0:
        return said == expected
    return all(said[key] == expected[key] for key in ("rows", "with_outcome", "no_outcome"))


def texts(value: Any) -> list[str]:
    """Every text of a document, keys among them."""
    if isinstance(value, dict):
        return [text for key, inner in value.items() for text in (key, *texts(inner))]
    if isinstance(value, list):
        return [text for inner in value for text in texts(inner)]
    return [value] if isinstance(value, str) else []


def shape(value: Any) -> Any:
    """A document with each value replaced by its type's name: what stands where, and as what."""
    if isinstance(value, dict):
        return {key: shape(inner) for key, inner in value.items()}
    if isinstance(value, list):
        return [shape(inner) for inner in value]
    return type(value).__name__
