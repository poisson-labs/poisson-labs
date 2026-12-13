"""The job's own Prove spec: the two files of `<home>/jobs/<job>/spec/`.

`prove.toml` is built from `poisson.toml` as it stands: the lab's rollout as the target, exactly
the plan's scenarios in the setup's order, the replicates, the outcomes the setup declares, its
capture table, and `[cost]` only when there is a figure to declare. `rollout.py` is one
statement that builds the rollout for the setup file and the folder the code is run from.
Neither file is ever written into the person's folder.
"""

from __future__ import annotations

import json
import os
import tempfile
import tomllib
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

SPEC_NAME = "prove.toml"
ROLLOUT_NAME = "rollout.py"
TARGET = "rollout:rollout"
APP_ERROR = "app_error"


@dataclass(frozen=True)
class Cost:
    """What a rollout is declared to cost: `0` for a run on recorded replies, or the costliest
    earlier conversation's figure with the words that say whose figure it is."""

    usd_per_rollout: Decimal
    basis: str | None = None


def read(path: Path) -> dict[str, Any] | None:
    """A setup file as TOML, or `None` when it cannot be read as one."""
    try:
        doc = tomllib.loads(Path(path).read_bytes().decode("utf-8"))
    except (OSError, ValueError):
        return None
    return doc if isinstance(doc, dict) else None


def _table(doc: dict[str, Any], *names: str) -> dict[str, Any]:
    held: Any = doc
    for name in names:
        held = held.get(name) if isinstance(held, dict) else None
    return held if isinstance(held, dict) else {}


def scenario_ids(doc: dict[str, Any]) -> list[str]:
    """The setup's scenarios in the setup's order: its scenario axis's values, else the ids of
    its `[[scenarios]]` tables."""
    values = _table(doc, "axes", "scenario").get("values")
    if isinstance(values, list) and values:
        return [v for v in values if isinstance(v, str)]
    tables = doc.get("scenarios")
    return [t["id"] for t in tables if isinstance(t, dict) and isinstance(t.get("id"), str)] if isinstance(tables, list) else []


def failures(doc: dict[str, Any]) -> list[str]:
    """The outcomes that are failures: the setup's `[outcomes] failure` in its order, then
    `app_error`, which every run can end with. These are the events Prove's gate is asked about."""
    held = _table(doc, "outcomes").get("failure")
    named = [held] if isinstance(held, str) else [one for one in held if isinstance(one, str)] if isinstance(held, list) else []
    out: list[str] = []
    for one in [*named, APP_ERROR]:
        if one and one not in out:
            out.append(one)
    return out


def replicates(doc: dict[str, Any]) -> int:
    """The setup's `[sweep] replicates`, 1 when it names none."""
    held = _table(doc, "sweep").get("replicates")
    return held if isinstance(held, int) and not isinstance(held, bool) and held > 0 else 1


def _value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, Decimal):
        return "0" if value == 0 else format(value, "f")
    if isinstance(value, float):
        return repr(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(_value(one) for one in value) + "]"
    raise TypeError(f"a spec holds no value of type {type(value).__name__}")


def _key(name: str) -> str:
    plain = name.replace("-", "").replace("_", "")
    return name if plain.isascii() and plain.isalnum() else json.dumps(name, ensure_ascii=False)


def build(doc: dict[str, Any], *, scenarios: list[str] | None, replicates_: int, cost: Cost | None) -> dict[str, Any]:
    """The spec as a document: exactly these keys, in this order."""
    known = scenario_ids(doc)
    picked = known if scenarios is None else [one for one in known if one in scenarios]
    outcomes = _table(doc, "outcomes")
    success = outcomes.get("success") if isinstance(outcomes.get("success"), str) else None
    failed = failures(doc)
    capture = _table(doc, "capture")
    limit = capture.get("max_observation_bytes", "none")
    spec: dict[str, Any] = {
        "target": TARGET,
        "target_id": _table(doc, "system").get("id"),
        "t_unit": _table(doc, "sweep").get("t_unit"),
        "replicates": replicates_,
        "axes": {"scenario": {"type": "categorical", "values": picked}},
        "declare": {"outcomes": [*([success] if success else []), *[one for one in failed if one != success]],
                    "failures": failed, "successes": [success] if success else []},
        "capture": {"instrument": [one for one in capture.get("instrument") or [] if isinstance(one, str)],
                    "content": capture.get("content") if isinstance(capture.get("content"), bool) else True,
                    "max_observation_bytes": limit if isinstance(limit, (str, int)) and not isinstance(limit, bool) else "none"},
    }
    for name, axis in _table(doc, "axes").items():
        if name != "scenario" and isinstance(axis, dict) and isinstance(axis.get("values"), list):
            spec["axes"][name] = {"type": "categorical", "values": list(axis["values"])}
    if cost is not None:
        spec["cost"] = {"usd_per_rollout": cost.usd_per_rollout, **({"basis": cost.basis} if cost.basis else {})}
    return spec


def text(spec: dict[str, Any]) -> str:
    """The spec as the TOML Prove reads."""
    lines = [f"{key} = {_value(spec[key])}" for key in ("target", "target_id", "t_unit", "replicates") if spec.get(key) is not None]
    for name, axis in spec["axes"].items():
        lines += ["", f"[axes.{_key(name)}]", *[f"{key} = {_value(value)}" for key, value in axis.items()]]
    for table in ("declare", "capture", "cost"):
        if table in spec:
            lines += ["", f"[{table}]", *[f"{key} = {_value(value)}" for key, value in spec[table].items()]]
    return "\n".join(lines) + "\n"


def rollout_text(setup: Path, code: Path) -> str:
    """`rollout.py`: one statement, with both paths as literals."""
    return ("from poisson_labs.harness import build_rollout\n\n"
            f"rollout = build_rollout({str(setup)!r}, repo={str(code)!r})\n")


def _write(path: Path, data: str) -> None:
    handle, name = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            out.write(data)
        os.replace(name, path)
    except BaseException:
        try:
            os.unlink(name)
        except OSError:
            pass
        raise


def write(folder: Path, *, setup: Path, code: Path, scenarios: list[str] | None, replicates_: int, cost: Cost | None) -> Path | None:
    """Write the job's spec folder and give back the spec's path, or `None` when the setup file
    cannot be read. `setup` is the file the rollout loads; `code` the folder its entry is
    imported from: the person's folder, or the export of a commit."""
    doc = read(setup)
    if doc is None:
        return None
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    _write(folder / ROLLOUT_NAME, rollout_text(setup, code))
    _write(folder / SPEC_NAME, text(build(doc, scenarios=scenarios, replicates_=replicates_, cost=cost)))
    return folder / SPEC_NAME


def written_replicates(folder: Path) -> int | None:
    """The replicates a job's spec was written with, read back from its `prove.toml`."""
    doc = read(folder / SPEC_NAME)
    held = doc.get("replicates") if doc is not None else None
    return held if isinstance(held, int) and not isinstance(held, bool) and held > 0 else None
