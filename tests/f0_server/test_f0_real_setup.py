"""The server on a setup file the real change library accepts (poisson-contract-tests 1.1.5).

**The scenarios.** The change library reads a setup file's scenarios as `[[scenarios]]` tables,
each with an `id`, and refuses any other form. The fixture's file names its eight so. The first
two tests here say what the server must do with such a file: read those ids as the system's
scenarios. They fail on a server that does not (one that reads `[scenarios] ids`, a form that
came from the fixture's old made-up file and that the library refuses). The shared tests that
plan a named scenario fail with them.

**The stand-in drift check.** It stands in for F9's drift check.
OT56, OT57, OT58 and F0.22 to F0.25 pass only while each hunk's `old` is found once in the
fixture's file, so a hunk left worded on an older file would make them fail for a reason that
is not the server's. The last two tests hold the hunks to the fixture's file as it is.
"""

from __future__ import annotations

import importlib.util
import json
import tomllib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from f0_support import REPO, Lab, fixture_module, holds, shared_support

AS_OF = datetime(2026, 11, 14, 12, 0, 0, tzinfo=timezone.utc)


def _engines() -> Any:
    spec = importlib.util.spec_from_file_location("f0_standin_engines", REPO / "tests" / "contract" / "standins" / "engines.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _parts(setup: Path) -> dict[str, dict]:
    """The parts the change library reads from this setup file. It raises when it refuses the file."""
    import poisson_graph.downstream as dwn1

    name = tomllib.loads(setup.read_text(encoding="utf-8"))["system"]["name"]
    answer = dwn1.downstream(setup=str(setup.resolve()), map_file=None, ask=dwn1.AskNode(name="orders-api", change_kind=None),
                             environment="local", repos={}, home=name, layer=None, core_changed_at=None, min_runs=30, as_of=AS_OF)
    return {n["name"]: n for n in json.loads(dwn1.to_json(answer))["map"]["nodes"]}


def _apply(text: str, hunk: dict[str, str]) -> str:
    assert text.count(hunk["old"]) == 1, f"the hunk's `old` is in the setup file {text.count(hunk['old'])} times, not once: {hunk['old']!r}"
    return text.replace(hunk["old"], hunk["new"], 1)


def test_f0_setup_scenarios_are_read_as_the_change_library_reads_them(lab: Lab) -> None:
    """The setup file names its scenarios as `[[scenarios]]` tables, the one form the change library
    accepts. O9 finds no problem in it, its `parsed` holds each of those ids, and a plan may name
    any of them."""
    text = (lab.folder / "poisson.toml").read_text(encoding="utf-8")
    named = [table["id"] for table in tomllib.loads(text)["scenarios"]]
    assert named == lab.fx.scenarios and len(named) == 8
    setup = lab.api.get(f"/systems/{lab.s}/setup").must_be(200).json
    assert setup["text"] == text and setup["problems"] == []
    missing = [one for one in named if not holds(setup["parsed"], one)]
    assert not missing, f"`parsed` holds none of the setup file's scenarios {missing}"
    for one in named:
        assert shared_support.plan(lab.api, lab.fx, "baseline", scenarios=[one])["scenarios"] == [one]


def test_f0_setup_a_scenario_the_file_does_not_name_is_still_refused(lab: Lab) -> None:
    """With the file's own scenarios read, a plan naming one it does not hold answers 400
    `unknown_scenario`, and a plan naming one it holds beside it answers the same."""
    known = lab.fx.scenarios[0]
    shared_support.plan(lab.api, lab.fx, "baseline", scenarios=[known])
    for scenarios in (["not-a-scenario"], [known, "not-a-scenario"]):
        shared_support.make_plan(lab.api, lab.fx, "baseline", scenarios=scenarios).must_be_error(400, "bad_request", "unknown_scenario")


def test_f0_standin_hunks_are_each_found_once_in_the_fixtures_setup_file(tmp_path: Path) -> None:
    """In the `setup_pending` scene the stand-in gives the scene's three changes, two pending and one
    citation-only, and each one's `old` is in the fixture's setup file exactly once."""
    built = fixture_module.build("setup_pending", tmp_path / "fixture")
    flags = json.loads((built / "fixture.json").read_text(encoding="utf-8"))["scenes"]["setup_pending"]["flags"]
    changes = _engines().Drift().pending(built / "repo", None)
    assert len([c for c in changes if not c["citation_only"]]) == flags["pending"]
    assert len([c for c in changes if c["citation_only"]]) == flags["applied"]
    text = (built / "repo" / "poisson.toml").read_text(encoding="utf-8")
    for change in changes:
        _apply(text, change["hunk"])
    moved = flags["moved"]
    cite = next(c for c in changes if c["citation_only"])
    assert f"{moved['file']}:{moved['from']}" in cite["hunk"]["old"] and f"{moved['file']}:{moved['to']}" in cite["hunk"]["new"]
    assert text.count(f"{moved['file']}:{moved['from']}") == 1, "the moved citation is in the file more than once, so one hunk cannot move it"
    assert _engines().Drift().pending(fixture_module.build("base", tmp_path / "base") / "repo", None) == []


def test_f0_standin_hunks_leave_a_setup_file_the_change_library_accepts(tmp_path: Path) -> None:
    """With each hunk applied alone, and with all three applied, the setup file is still one the real
    change library reads; the tool added is a tool of the map and the part added is a part of it."""
    built = fixture_module.build("setup_pending", tmp_path / "fixture")
    setup = built / "repo" / "poisson.toml"
    text = setup.read_text(encoding="utf-8")
    before = _parts(setup)
    changes = _engines().Drift().pending(built / "repo", None)
    seen: dict[str, set[str]] = {}
    for change in changes:
        setup.write_text(_apply(text, change["hunk"]), encoding="utf-8")
        seen[change["key"]] = set(_parts(setup)) - set(before)
    assert seen == {"tool-added:orders-api:escalate": {"escalate"}, "call-added:cs-agents:escalate": {"escalations"},
                    "cite-moved:agent/tools.py:21": set()}, seen
    whole = text
    for change in changes:
        whole = _apply(whole, change["hunk"])
    setup.write_text(whole, encoding="utf-8")
    after = _parts(setup)
    assert set(after) - set(before) == {"escalate", "escalations"}
    assert after["escalate"]["kind"] == "tool" and after["escalations"]["kind"] == "service"
    assert after["escalations"]["paths"] == ["agent/app.py"]
