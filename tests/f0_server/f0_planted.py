"""A comparison whose every source holds a planted word: the stored rows of its two runs, the
setup file, the job's own file, Prove's kept document and the consent file.

`plant(lab, word)` writes `word` as a tool's name where a tool's name belongs, and inside a name a
person chose everywhere else. `PLACES` says where in the record each plant is read, so a test can
hold first that the plant reached the record and then what became of it.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

from f0_support import Lab, q

#: Prove's own ids of the runs of the comparison `Lab.swap`.
RUNS = ("prove-run-base-1", "prove-run-arm-12")
SCENARIO, OUTCOME = "refund-simple", "resolved"


def job_file(lab: Lab, name: str) -> Path:
    return lab.home / "jobs" / name / "job.json"


def edit_json(file: Path, change: Callable[[Any], None]) -> None:
    doc = json.loads(file.read_text(encoding="utf-8"))
    change(doc)
    file.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")


def edit_rows(lab: Lab, run: str, change: Callable[[int, dict], None]) -> None:
    file = lab.tools.store / run / "rows.jsonl"
    rows = [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines()]
    for index, row in enumerate(rows):
        change(index, row)
    file.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def tool_span(name: str) -> dict:
    return {"span_id": "planted-0", "parent_id": None, "kind": "tool", "name": name, "start_ns": 1, "end_ns": 2, "input": None,
            "output": None, "error": None, "attrs": {"tool.name": name}, "operation": None, "step_name": None}


def renamed(value: Any, names: dict[str, str]) -> Any:
    """A document with each of these names written another way, wherever it stands as a word of its
    own. A number kept as its own characters is left as it is."""
    if isinstance(value, dict):
        return {renamed(key, names): renamed(inner, names) for key, inner in value.items()}
    if isinstance(value, list):
        return [renamed(inner, names) for inner in value]
    if type(value) is str:
        for old, new in names.items():
            value = re.sub(rf"(?<![^\W_]){re.escape(old)}(?![^\W_])", lambda _, new=new: new, value)
    return value


def within(word: str) -> dict[str, str]:
    """The names a person chose, each with the word in it."""
    return {"scenario": f"refund-{word}", "outcome": f"{word}_settled", "branch": f"fix/{word}-again", "base_branch": f"release/{word}",
            "model": f"tuned/{word}", "ref": f"tag-{word}", "version": f"2026.11-{word}", "parent": f"2026.10-{word}", "by": f"Sam {word}"}


def plant(lab: Lab, word: str) -> dict[str, str]:
    names = within(word)

    def row(index: int, held: dict) -> None:
        if held["config"]["scenario"] == SCENARIO:
            held["config"]["scenario"] = names["scenario"]
        held["config"]["condition"] = f"tool:{word}#1=lost_reply"
        if held["outcome"] == OUTCOME:
            held["outcome"] = names["outcome"]
        held["meta"].setdefault("trace", {"schema": "poisson-prove.trace/1", "spans": []})["spans"].append(tool_span(word))
        held["meta"]["lab"] = {"mode": "live", "model": names["model"], "pinned_date": "2026-11-01"}
        if index == 0:
            held["error"] = f"{word}: the reply was lost"

    for run in RUNS:
        edit_rows(lab, run, row)

    file = lab.folder / "poisson.toml"
    text = file.read_text(encoding="utf-8")
    quoted = {key: json.dumps(name) for key, name in names.items()}
    for old, new in ((f'"{SCENARIO}"', quoted["scenario"]), (f'"{OUTCOME}"', quoted["outcome"]), ('"gpt-4.1"', quoted["model"]),
                     ('version = "2026.11"', f'version = {quoted["version"]}\nparent = {quoted["parent"]}'),
                     ('"check_policy"', json.dumps(word))):
        assert old in text, old
        text = text.replace(old, new)
    file.write_text(text, encoding="utf-8")

    def job(doc: dict) -> None:
        doc["comparison"]["arm"].update(model=names["model"], ref=names["ref"])
        doc["runs"][0]["commit"]["branch"] = names["branch"]
        started = doc["job"]["started"]
        if started is not None and started.get("pr"):
            started["pr"].update(branch=names["branch"], base_branch=names["base_branch"])

    made = lab.swap["name"]
    edit_json(job_file(lab, made), job)
    diff = job_file(lab, made).parent / "diff.json"
    diff.write_text(json.dumps(renamed(json.loads(diff.read_text(encoding="utf-8")), {SCENARIO: names["scenario"], OUTCOME: names["outcome"]}))
                    + "\n", encoding="utf-8")
    for send in (True, False):                       # each turn of the switch keeps a consent line
        lab.api.put(f"/systems/{lab.s}/send", {"send": send, "tool_names": "clear", "key_env": None, "by": names["by"]}).must_be(200)
    lab.backend.restart()
    return names


def at(record: dict, path: str) -> list[Any]:
    """Every value of a record at `path`, written as the format writes a field: `runs[].rows[].outcome`."""
    held: list[Any] = [record]
    for part in path.split("."):
        name, many = part.removesuffix("[]"), part.endswith("[]")
        held = [one[name] for one in held if isinstance(one, dict) and one.get(name) is not None]
        if many:
            held = [inner for one in held for inner in one]
    return held


#: Each field of the record a plant is read in, with the name that stands there (`tool`: the word itself).
PLACES = {
    "runs[].rows[].tools_called[]": "tool", "runs[].manifest.declared.steps[]": "tool", "runs[].rows[].error_type": "tool",
    "runs[].rows[].config.scenario": "scenario", "setup.scenario_ids[]": "scenario", "runs[].rows[].outcome": "outcome",
    "setup.outcomes.success": "outcome", "runs[].manifest.declared.outcomes[]": "outcome", "comparison.prove.events[]": "outcome",
    "runs[].model": "model", "setup.model.requested": "model", "comparison.arm_detail.model": "model", "comparison.arm_detail.ref": "ref",
    "system.branch": "branch", "system.version": "version", "system.parent": "parent", "consent[].by": "by",
}


def record(lab: Lab, name: str) -> Any:
    return lab.api.get(f"/results/{q(name)}/preview").must_be(200)


def keyed(lab: Lab) -> str:
    """Tool names keyed under the fixture's own names key, whose variable the loader sets. The key."""
    variable = lab.fx.environ_names["names_key"]
    lab.api.put(f"/systems/{lab.s}/send", {"send": False, "tool_names": "keyed", "key_env": variable, "by": None}).must_be(200)
    return lab.fx.markers["names_key"]


def texts(value: Any) -> Iterator[str]:
    """Every text of a document, keys among them."""
    if isinstance(value, dict):
        for key, inner in value.items():
            yield key
            yield from texts(inner)
    elif isinstance(value, list):
        for inner in value:
            yield from texts(inner)
    elif isinstance(value, str):
        yield value
