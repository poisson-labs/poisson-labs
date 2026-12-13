"""The fixture's setup file is one the real change library accepts, and the fixture's map,
`declared` and downstream envelopes are what that library prints for the fixture itself (1.1.5).

These need `poisson-graph` (0.1.0) installed beside the package. Where it is not, each test is
skipped and says so: the package itself needs only pytest. They run no agent, no model and no key.
"""

from __future__ import annotations

import json
import sys
import tomllib
from datetime import datetime, timezone
from pathlib import Path

import pytest

import proof_backend
from poisson_contract_tests import fixture as fixture_module

dwn1 = pytest.importorskip("poisson_graph.downstream", reason="poisson-graph is not installed, so the real library was not asked")

HERE = Path(__file__).resolve().parent
SOURCE = fixture_module.SOURCE
AS_OF = datetime(2026, 11, 14, 12, 0, 0, tzinfo=timezone.utc)


def asked(setup: Path) -> dict:
    """The library's answer to one question on this setup file alone: no repo, no layer."""
    name = tomllib.loads(setup.read_text(encoding="utf-8"))["system"]["name"]
    answer = dwn1.downstream(setup=str(setup.resolve()), map_file=None, ask=dwn1.AskNode(name="orders-api", change_kind=None),
                             environment="local", repos={}, home=name, layer=None, core_changed_at=None, min_runs=30, as_of=AS_OF)
    return json.loads(dwn1.to_json(answer))


def parts_of(envelope: dict) -> dict[str, dict]:
    return {n["name"]: n for n in envelope["map"]["nodes"] if n["kind"] not in ("tool", "scenario")}


def test_the_library_accepts_every_setup_file_of_the_fixture():
    """`repo/poisson.toml`, each scene's own and `second/poisson.toml` are each a setup file the library
    reads, with the fixture's four parts, the agent's named as the system is, and its eight scenarios."""
    manifest = json.loads((SOURCE / "fixture.json").read_text(encoding="utf-8"))
    files = sorted(SOURCE.rglob("poisson.toml"))
    assert len(files) >= 4, files
    for file in files:
        system = tomllib.loads(file.read_text(encoding="utf-8"))["system"]["name"]
        envelope = asked(file)
        parts = parts_of(envelope)
        assert set(parts) == {system, "orders-api", "policy-store", "notifier"}, f"{file}: {sorted(parts)}"
        assert parts[system]["kind"] == "agent" and parts[system]["paths"] == ["agent/app.py"]
        assert parts["orders-api"]["paths"] == ["agent/tools.py"] and parts["policy-store"]["paths"] == ["policies/refunds.md"]
        assert parts["notifier"]["repo"] == "cs-policies" and parts["notifier"]["paths"] == []
        scenarios = sorted(n["name"] for n in envelope["map"]["nodes"] if n["kind"] == "scenario")
        assert scenarios == sorted(manifest["system"]["scenarios"]), f"{file}: {scenarios}"


def test_the_manifests_parts_are_the_setup_files_tables():
    """`fixture.json`'s `system.parts` names each `[depends]` table of `repo/poisson.toml` with its repo and paths."""
    manifest = json.loads((SOURCE / "fixture.json").read_text(encoding="utf-8"))
    tables = tomllib.loads((SOURCE / "repo" / "poisson.toml").read_text(encoding="utf-8"))["depends"]
    assert set(tables) == set(manifest["system"]["parts"])
    for name, part in manifest["system"]["parts"].items():
        assert tables[name]["repo"] == part["repo"] and tables[name].get("paths", []) == part["paths"], name
        assert part["node"] == f"{tables[name]['kind']}:{name}"


def test_the_kept_documents_are_what_the_library_prints_for_the_fixture_itself(tmp_path):
    """Asked the fixture's six questions on a freshly built `base` folder, with the inputs the lab's own layer
    gives it, the library prints each kept envelope byte for byte; the map and `declared` are the first one's."""
    sys.path.insert(0, str(HERE.parent / "tools"))
    try:
        import build_upstream
    finally:
        sys.path.pop(0)
    made = build_upstream.ask_all(tmp_path.resolve())
    manifest = json.loads((SOURCE / "fixture.json").read_text(encoding="utf-8"))
    assert [c["case"] for c in manifest["upstream"]["cases"]] == list(build_upstream.CASES) == list(made)
    for case in manifest["upstream"]["cases"]:
        request, text = made[case["case"]]
        assert (SOURCE / case["envelope"]).read_text(encoding="utf-8") == text + "\n", f"the kept {case['case']} envelope is not what the library prints"
        if case["case"] != "working_tree":  # its request keeps the baseline's stated commit, which no repo holds (FIXTURE.md)
            assert case["request"] == request, case["case"]
    first = json.loads(made["node"][1])
    assert json.loads((SOURCE / manifest["upstream"]["map"]).read_text(encoding="utf-8")) == first["map"]
    assert json.loads((SOURCE / manifest["upstream"]["declared"]).read_text(encoding="utf-8")) == first["declared"]


def test_the_setup_file_the_throwaway_backend_writes_is_still_one_the_library_accepts(tmp_path):
    """Each pending change of the harness's throwaway backend, once accepted (O14), leaves a setup file the
    library reads, with the change's table among its parts."""
    built = fixture_module.build("setup_pending", tmp_path / "fixture")
    backend = proof_backend.ProofLoader("local").start(built, tmp_path / "work", {})
    try:
        pending = backend.pending()
        assert len(pending) == 2
        before = set(parts_of(asked(backend.setup_file())))
        for change in pending:
            assert backend._O14(None, {"change": change["name"]}, {}) is not None
            after = set(parts_of(asked(backend.setup_file())))
            assert len(after - before) == 1, f"accepting {change['name']} added {sorted(after - before)}"
            before = after
    finally:
        backend._stop()
