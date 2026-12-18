"""The file (F9.16 to F9.19). Lanes S and U.

F9.16's change-library half runs poisson-graph 0.1.0 itself, at $0, in a child process: its
downstream reader, given the setup file alone. Its harness half loads the written file in
F11's `poisson_labs.harness`.
"""

from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import f9_repos as repos
import f9_support as s

LIBRARY = r'''
import json, sys, tomllib
from datetime import datetime, timezone
import poisson_graph.downstream as dwn1
setup = sys.argv[1]
name = tomllib.loads(open(setup, encoding="utf-8").read())["system"]["name"]
try:
    answer = dwn1.downstream(setup=setup, map_file=None, ask=dwn1.AskNode(name=name, change_kind=None), environment="local",
                             repos={}, home=name, layer=None, core_changed_at=None, min_runs=30,
                             as_of=datetime(2026, 11, 25, 12, 0, 0, tzinfo=timezone.utc))
    doc = json.loads(dwn1.to_json(answer))
    print(json.dumps({"ok": doc.get("error") is None, "doc": doc}))
except Exception as error:
    print(json.dumps({"ok": False, "error": type(error).__name__ + ": " + str(error)}))
'''


def _written(tmp_path: Path, kind: str = "agents") -> tuple[repos.Repo, dict, str]:
    builder = repos.BUILDERS[kind]
    repo = builder(tmp_path / repos.SYSTEM)
    proposal = s.propose(repo.folder)
    text = s.accepted_text(proposal)
    (repo.folder / "poisson.toml").write_text(text, encoding="utf-8")
    return repo, proposal, text


# ---------------------------------------------------------------- F9.16

@pytest.mark.parametrize("kind", ["chat", "agents", "anthropic"])
def test_f9_16_the_proposed_file_passes_o10_with_no_problem(served, tmp_path: Path, kind: str) -> None:
    """F9.16: the proposed file passes O10 with no problem, as proposed (markers, an empty cap)
    and as accepted (the cap typed into `[cap] usd`)."""
    lab = served()
    repo = repos.BUILDERS[kind](tmp_path / repos.SYSTEM)
    name = lab.register(repo.folder)["name"]
    assert name == repos.SYSTEM
    proposal = s.propose(repo.folder)
    for text in (proposal["text"], s.accepted_text(proposal)):
        reply = lab.api.post("/setup/check", {"system": name, "text": text}).must_be(200).json
        assert reply["problems"] == [], reply["problems"]


@pytest.mark.parametrize("kind", ["chat", "agents", "anthropic"])
def test_f9_16_the_written_file_loads_in_the_change_librarys_reader_and_the_agent_carries_paths(tmp_path: Path, kind: str) -> None:
    """F9.16: the file loads in the change library's reader (poisson-graph 0.1.0, run here
    at $0), and the agent's table carries `paths`."""
    repo, proposal, text = _written(tmp_path, kind)
    table = s.toml(text)
    agent = table["depends"][table["system"]["name"]]
    assert agent["kind"] == "agent" and agent["paths"] and all(isinstance(p, str) for p in agent["paths"]), agent
    assert all(not p.startswith("/") and ".." not in Path(p).parts for p in agent["paths"])
    done = subprocess.run([sys.executable, "-c", LIBRARY, str(repo.folder / "poisson.toml")], capture_output=True, text=True,
                          timeout=120)
    assert done.returncode == 0, done.stderr[-2000:]
    answer = json.loads(done.stdout.strip().splitlines()[-1])
    assert answer["ok"], answer.get("error") or answer["doc"].get("error")


@pytest.mark.parametrize("kind", ["chat", "agents", "anthropic"])
def test_f9_16_h4_the_written_file_holds_every_table_the_harness_loader_requires(tmp_path: Path, kind: str) -> None:
    """The written file holds `schema`, `[system]` with `name` and `id`, and every table the
    harness's loader requires, the scenarios inline with their `input`."""
    repo, proposal, text = _written(tmp_path, kind)
    table = s.toml(text)
    assert table["schema"] == s.SETUP_SCHEMA
    for name in s.REQUIRED_TABLES:
        assert name in table, f"[{name}] is missing"
    assert table["system"]["name"] == repos.SYSTEM and isinstance(table["system"]["id"], str) and table["system"]["id"]
    assert [one["id"] for one in table["scenarios"]] == list(repo.scenarios)
    assert all(one["input"] == repos.INPUTS[one["id"]] for one in table["scenarios"])
    assert table["axes"]["scenario"]["values"] == list(repo.scenarios)
    assert table["rule"] and table["outcomes"]["default"] in [table["outcomes"]["success"], *table["outcomes"]["failure"]]
    provider = "anthropic" if kind == "anthropic" else "openai"
    assert provider in [row["name"] for row in table["hosts"]], table["hosts"]
    assert table["cap"] == {"usd": 2.0}
    assert set(table["sweep"]) >= {"target_id", "t_unit", "horizon", "replicates"}


def test_f9_16_h4_the_written_file_loads_in_the_harness_loader(tmp_path: Path) -> None:
    """The written file loads in the harness's loader,
    `poisson_labs.harness.setup.load_setup`."""
    repo, _, _ = _written(tmp_path, "agents")
    harness = s.lab("poisson_labs.harness.setup")
    harness.load_setup(repo.folder / "poisson.toml", repo=repo.folder)


# ---------------------------------------------------------------- F9.17: what is never in the file

PLANTED = {
    **{f"a key's value {n}": v for n, v in enumerate(s.KEY_VALUES)},
    "an absolute path": "/Users/made-up/shop-agent/agent/app.py",
    "a home path": "~/shop-agent/agent/app.py",
    "a drive path": "C:\\shop-agent\\agent\\app.py",
    "a dot-dot path": "agent/../../elsewhere/app.py",
    "a commit": "4e1f0c9b2d7a8e6f5c3b1a0d9e8f7c6b5a4d3e2f",
    "a time": "2026-11-25T10:00:00Z",
}


@pytest.mark.parametrize("what", sorted(PLANTED))
def test_f9_17_o10_refuses_each_with_its_line_and_key_and_never_repeats_the_value(served, tmp_path: Path, what: str) -> None:
    """F9.17: a text holding a key's value, an absolute path, a `..` path, a commit
    or a time is refused by O10 with the line, the key and one sentence; the value is not
    repeated in the sentence. O12 refuses the same text and writes nothing."""
    lab = served()
    repo = repos.chat(tmp_path / repos.SYSTEM)
    name = lab.register(repo.folder)["name"]
    clean = s.accepted_text(s.propose(repo.folder))
    value = PLANTED[what]
    lines = clean.splitlines(keepends=True)
    at = next(i for i, line in enumerate(lines) if line.strip() == "[system]")
    lines.insert(at + 1, f"note = {json.dumps(value)}\n")
    text = "".join(lines)
    problems = lab.api.post("/setup/check", {"system": name, "text": text}).must_be(200).json["problems"]
    mine = [p for p in problems if p["key"] == "system.note"]
    assert len(mine) == 1, problems
    assert mine[0]["line"] == at + 2 and isinstance(mine[0]["sentence"], str) and mine[0]["sentence"]
    for problem in problems:
        assert value not in problem["sentence"] and "F9KEYMARKER" not in problem["sentence"], problem
        assert value not in json.dumps(problem, ensure_ascii=False), problem
    reply = lab.accept(name, text)
    assert reply.status == 400, reply.text
    assert not (repo.folder / "poisson.toml").exists()


def test_f9_17_a_date_a_relative_path_and_a_citation_are_not_refused(served, tmp_path: Path) -> None:
    """A date alone, a relative path and the `cited` lists are no problem.

    The check refuses a key the loader does not know, as `note` in `[system]` is, so the
    relative path stands in `[agent]`, a table the loader lets through for the lab's other
    parts."""
    lab = served()
    repo = repos.chat(tmp_path / repos.SYSTEM)
    name = lab.register(repo.folder)["name"]
    text = s.accepted_text(s.propose(repo.folder)) + '\n[pin]\ndate = "2026-11-25"\n'
    text += '\n[agent]\nnote = "agent/app.py"\n'

    assert lab.api.post("/setup/check", {"system": name, "text": text}).must_be(200).json["problems"] == []


# ---------------------------------------------------------------- F9.18: O14 writes only its hunk

def test_f9_18_o14_changes_exactly_the_hunk_and_keeps_every_byte_around_it(served, tmp_path: Path) -> None:
    """F9.18 (OT56): with comments, blank lines and a table order of the person's own outside
    the hunk, in a file the person accepted as it stands, every byte outside it is the same
    after O14. A key the loader does not know is no longer planted: a file that holds one is not
    accepted, and one change is accepted only into an accepted file."""
    lab = served()
    repo = repos.chat(tmp_path / repos.SYSTEM)
    lab.up(repo.folder)
    file = repo.folder / "poisson.toml"
    text = file.read_text(encoding="utf-8")
    parts = text.split("\n[capture]\n", 1)
    capture, rest = parts[1].split("\n[", 1)
    edited = ("# Our own notes, kept as they are.\n\n" + parts[0].replace("[system]\n", "[system]\n# team note: kept   # ours\n", 1)
              + "\n[" + rest + "\n\n\n[capture]   # moved down by hand\n" + capture + "\n")
    # The person's own notes and order are accepted as the file stands: one change is accepted
    # only into a file a person has accepted.
    lab.accept(repos.SYSTEM, edited).must_be(200)
    assert file.read_text(encoding="utf-8") == edited
    repo.write("scenarios/cases.jsonl", repo.read("scenarios/cases.jsonl") + repos.scenario_lines(("late-parcel",)))
    found = [c for c in s.pending(repo.folder, s.registration(repo.folder)["setup_sha256"]) if c["key"] == "scenarios"]
    assert len(found) == 1, found
    old, new = found[0]["hunk"]["old"], found[0]["hunk"]["new"]
    assert edited.count(old) == 1
    item = next(c for c in lab.changes(repos.SYSTEM)["items"] if "late-parcel" in c["hunk"])
    lab.api.post(f"/systems/{repos.SYSTEM}/setup/changes/{item['id']}/accept").must_be(200)
    after = file.read_text(encoding="utf-8")
    assert after == edited.replace(old, new, 1), "O14 wrote more than its hunk"
    for kept in ("# Our own notes, kept as they are.", "# team note: kept   # ours", "[capture]   # moved down by hand"):
        assert kept in after


# ---------------------------------------------------------------- F9.19: who writes poisson.toml

WRITERS = ("write_atomic", "write_text", "write_bytes", "replace", "rename", "copy", "copyfile", "copy2", "move", "dump")
#: The four handlers, and `poisson look`'s one write: the proposal, in the look's own copy of
#: the repo, which it removes before it ends. The repo looked at is never written.
ALLOWED = {("server/_calls.py", "o12"), ("server/_calls.py", "o14"), ("server/_calls.py", "o17"), ("server/_lab.py", "drift"),
           ("look.py", "repo")}


def _mentions_setup(node: ast.AST, names: set[str]) -> bool:
    for sub in ast.walk(node):
        if isinstance(sub, ast.Constant) and sub.value == "poisson.toml":
            return True
        if isinstance(sub, ast.Attribute) and sub.attr == "SETUP_NAME":
            return True
        if isinstance(sub, ast.Name) and (sub.id == "SETUP_NAME" or sub.id in names):
            return True
    return False


def test_f9_19_only_o12_o14_o13s_citation_write_and_o17_write_poisson_toml() -> None:
    """F9.19: no path in the lab's source writes `poisson.toml` except O12's, O14's, O13's
    citation-only (`drift`) and O17's handlers."""
    s.lab()
    root = s.REPO / "src" / "poisson_labs"
    found: list[tuple[str, str, int]] = []
    for path in sorted(root.rglob("*.py")):
        rel = path.relative_to(root).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for func in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
            names: set[str] = set()
            for node in ast.walk(func):
                if isinstance(node, ast.Assign) and _mentions_setup(node.value, names):
                    names |= {t.id for t in node.targets if isinstance(t, ast.Name)}
            for node in ast.walk(func):
                if not isinstance(node, ast.Call):
                    continue
                callee = node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id if isinstance(node.func, ast.Name) else ""
                opened = callee == "open" and any(isinstance(a, ast.Constant) and isinstance(a.value, str) and set(a.value) & set("wax+")
                                                  for a in node.args[1:2] + [k.value for k in node.keywords if k.arg == "mode"])
                if callee not in WRITERS and not opened:
                    continue
                target = [node.func.value] if isinstance(node.func, ast.Attribute) and callee in ("write_text", "write_bytes", "replace", "rename") else []
                if any(_mentions_setup(a, names) for a in [*node.args, *target, *[k.value for k in node.keywords]]):
                    found.append((rel, func.name, node.lineno))
    outside = sorted({(rel, name) for rel, name, _ in found} - ALLOWED)
    assert outside == [], f"poisson.toml is written outside the four handlers: {outside}"
    assert {(rel, name) for rel, name, _ in found} >= {("server/_calls.py", "o12"), ("server/_calls.py", "o14")}, found
