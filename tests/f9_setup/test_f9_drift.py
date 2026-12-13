"""Keeping it current (F9.20 to F9.30, F9.37, F9.42).
Lanes S and U.

A repo is set up through the server as a person's `a` on all four blocks leaves it
(`Served.up`: O8, then O12 with the proposal accepted), then moved: a line, a file, a value.
"""

from __future__ import annotations

import ast
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

import pytest

import f9_repos as repos
import f9_support as s

DECISION = re.compile(r"^(system\.entry|system\.model|scenarios|outcomes|agent\.paths|depends\.[^\s]+)$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
UTC = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$")


def _set_up(lab: Any, tmp_path: Path, kind: str = "chat") -> repos.Repo:
    repo = repos.BUILDERS[kind](tmp_path / repos.SYSTEM)
    lab.up(repo.folder)
    return repo


def _push_lines_down(repo: repos.Repo, rel: str = "agent/app.py", n: int = 3) -> None:
    """Every line of the file moves down `n`, and nothing else in it changes."""
    text = repo.read(rel)
    head, _, rest = text.partition('"""\n')
    repo.write(rel, head + '"""\n' + "\n" * n + rest if rest else "\n" * n + text)


def _file(repo: repos.Repo) -> str:
    return (repo.folder / "poisson.toml").read_text(encoding="utf-8")


def _cited(text: str) -> set[str]:
    return set(re.findall(r'"(?:[a-z0-9-]+:)?([A-Za-z0-9_./-]+:\d+)"', text))


# ---------------------------------------------------------------- F9.20: when pending runs

def test_f9_20_the_module_holds_no_thread_timer_or_watcher() -> None:
    """F9.20: no thread, timer or file watcher exists in the module."""
    banned = ("threading", "sched", "watchdog", "inotify", "kqueue", "FSEvents", "signal", "asyncio", "concurrent",
              "multiprocessing", "_thread")
    for name in (s.SETUP, s.SKILL):
        module = s.lab(name)
        file = Path(module.__file__)
        for path in (sorted(file.parent.rglob("*.py")) if file.name == "__init__.py" else [file]):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                    [node.module or ""] if isinstance(node, ast.ImportFrom) else []
                for one in names:
                    assert one.split(".")[0] not in banned, f"{path.name} imports {one}"
                if isinstance(node, ast.Attribute) and node.attr in ("sleep", "Timer", "setitimer", "alarm"):
                    raise AssertionError(f"{path.name} uses {node.attr}")


def test_f9_20_nothing_calls_pending_while_nobody_asks(served, tmp_path: Path) -> None:
    """F9.20: with the server up and nothing asked, `pending` is never called: no timer in the
    server either."""
    calls: list[float] = []
    setup = s.lab()

    def counted(folder: Any, accepted: Any) -> Any:
        calls.append(time.monotonic())
        return setup.pending(folder, accepted)

    lab = served(engines={"propose": setup.propose, "pending": counted})
    _set_up(lab, tmp_path)
    calls.clear()
    time.sleep(3.5)
    assert calls == [], f"pending ran {len(calls)} times with nobody asking"


def test_f9_20_the_read_only_counts_call_pending_and_write_nothing(served, tmp_path: Path) -> None:
    """F9.20, the read-only counts: O6, O7 and O9 call `pending` read-only for their counts and
    write nothing; O13 itself writes the citation-only change."""
    lab = served()
    repo = _set_up(lab, tmp_path)
    _push_lines_down(repo)
    before = s.snapshot(repo.folder)
    for path in ("/systems", f"/systems/{repos.SYSTEM}", f"/systems/{repos.SYSTEM}/setup"):
        lab.api.get(path).must_be(200)
    assert s.snapshot(repo.folder) == before, "a count wrote to the repo"
    applied = lab.changes(repos.SYSTEM)["applied"]
    assert applied, "O13 applied no citation"
    assert _file(repo) != before["poisson.toml"].decode("utf-8")


def test_f9_20_poisson_setup_is_a_moment_and_poisson_doctor_is_not(served, tmp_path: Path) -> None:
    """F9.20, `poisson setup` as a moment: `poisson setup` asks O13, so a moved citation
    is written; `poisson doctor` never asks O13 and writes nothing."""
    lab = served()
    repo = _set_up(lab, tmp_path)
    _push_lines_down(repo)
    before = _file(repo)
    mark = lab.mark()
    doctor = s.poisson("doctor", "--dir", str(repo.folder), env=lab.environ(), cwd=repo.folder)
    assert doctor.returncode in (0, 1), doctor.stderr
    assert "O13" not in lab.calls(since=mark) and _file(repo) == before, "doctor asked O13"
    mark = lab.mark()
    done = s.poisson("setup", "--dir", str(repo.folder), env=lab.environ(), cwd=repo.folder)
    assert done.returncode == 0, done.stderr
    assert "O13" in lab.calls(since=mark)
    assert _file(repo) != before, "poisson setup did not apply the moved citation"


def test_f9_20_building_a_plan_is_a_moment(served, tmp_path: Path) -> None:
    """F9.20, a plan built as a moment: when a plan is built (O20), O13's look runs: a moved
    citation is written, and the plan carries `setup_behind`."""
    lab = served()
    repo = _set_up(lab, tmp_path)
    _push_lines_down(repo)
    before = _file(repo)
    lab.plan(repos.SYSTEM).must_be(201)
    assert _file(repo) != before, "building a plan did not look"


def test_f9_20_opening_the_chat_is_a_moment(served, tmp_path: Path) -> None:
    """F9.20, the chat opening as a moment: when the chat opens on a system's folder it asks
    O13."""
    lab = served()
    repo = _set_up(lab, tmp_path)
    _push_lines_down(repo)
    before = _file(repo)
    mark = lab.mark()
    s.poisson("--dir", str(repo.folder), env=lab.environ(), cwd=repo.folder, stdin="/exit\n")
    assert "O13" in lab.calls(since=mark), lab.calls(since=mark)
    assert _file(repo) != before


# ---------------------------------------------------------------- F9.21, F9.22: the person's edit

def test_f9_21_a_hand_edit_with_the_repo_unchanged_is_never_proposed_back(served, tmp_path: Path) -> None:
    """F9.21: a key the person edited by hand, with the repo's
    evidence unchanged, gives no change on every later look."""
    lab = served()
    repo = _set_up(lab, tmp_path)
    file = repo.folder / "poisson.toml"
    text = _file(repo)
    edited = text.replace(f'requested = "{repos.MODEL}"', 'requested = "gpt-4.1-nano"', 1)
    edited = edited.replace(repos.INPUTS["order-status"], "Where is my parcel, please?", 1)
    assert edited.count("gpt-4.1-nano") == 1 and "Where is my parcel" in edited
    file.write_text(edited, encoding="utf-8")
    for _ in range(3):
        page = lab.changes(repos.SYSTEM)
        assert page["items"] == [] and page["applied"] == [], page
        assert lab.setup_of(repos.SYSTEM)["behind"] == 0
    assert _file(repo) == edited
    assert s.pending(repo.folder, s.registration(repo.folder)["setup_sha256"]) == []


def test_f9_22_a_changed_evidence_gives_one_change_placed_against_the_file_as_it_stands(served, tmp_path: Path) -> None:
    """F9.22: a key whose evidence changed gives one change whose `old` occurs exactly once in
    the file as it stands, the person's edits included, and whose `new` differs from `old`
    only in that key's lines."""
    lab = served()
    repo = _set_up(lab, tmp_path)
    file = repo.folder / "poisson.toml"
    edited = "# ours, kept\n" + _file(repo).replace("[system]\n", '[system]\nteam_note = "ours"\n', 1)
    file.write_text(edited, encoding="utf-8")
    repo.write("agent/app.py", repo.read("agent/app.py").replace(f'model="{repos.MODEL}"', 'model="gpt-4.1-mini"'))
    changes = s.pending(repo.folder, s.registration(repo.folder)["setup_sha256"])
    mine = [c for c in changes if c["key"] == "system.model"]
    assert len(mine) == 1 and len(changes) == 1, [c["key"] for c in changes]
    old, new = mine[0]["hunk"]["old"], mine[0]["hunk"]["new"]
    assert edited.count(old) == 1, "old is not found once in the file as it stands"
    after = edited.replace(old, new, 1)
    before_t, after_t = s.toml(edited), s.toml(after)
    assert after_t["model"]["requested"] == "gpt-4.1-mini"
    assert {k: v for k, v in before_t.items() if k != "model"} == {k: v for k, v in after_t.items() if k != "model"}
    assert {k: v for k, v in before_t["model"].items() if k != "requested"} == \
        {k: v for k, v in after_t["model"].items() if k != "requested"}
    assert after.startswith("# ours, kept\n") and 'team_note = "ours"' in after
    assert mine[0]["citation_only"] is False and mine[0]["alters"] == "meaning"


# ---------------------------------------------------------------- F9.23: a change that cannot be placed

def test_f9_23_a_change_that_cannot_be_placed_has_no_hunk_and_cannot_be_accepted(served, tmp_path: Path) -> None:
    """F9.23: with the key's own lines found twice in the file, the change has `hunk: null`
    and the could-not-place sentence (`NOT_PLACED`) as its first evidence; O14 on it answers
    `refused` and the file is unchanged."""
    lab = served()
    repo = _set_up(lab, tmp_path)
    file = repo.folder / "poisson.toml"
    text = _file(repo)
    model = re.search(r"(?ms)^\[model\]\n.*?(?=^\[)", text).group(0)
    edited = text.replace("[system]\n", "[system]\nnotes = '''\n" + model + "'''\n", 1)
    file.write_text(edited, encoding="utf-8")
    repo.write("agent/app.py", repo.read("agent/app.py").replace(f'model="{repos.MODEL}"', 'model="gpt-4.1-mini"'))
    mine = [c for c in s.pending(repo.folder, None) if c["key"] == "system.model"]
    assert len(mine) == 1 and mine[0]["hunk"] is None, mine
    assert mine[0]["evidence"][0] == {"what": "change", "value": s.NOT_PLACED, "cited": mine[0]["evidence"][0]["cited"]}
    items = lab.changes(repos.SYSTEM)["items"]
    placed = [c for c in items if c["hunk"] is None]
    assert len(placed) == 1 and placed[0]["evidence"][0]["value"] == s.NOT_PLACED, items
    reply = lab.api.post(f"/systems/{repos.SYSTEM}/setup/changes/{placed[0]['id']}/accept")
    assert reply.status == 409 and reply.json["error"] == "refused", reply.text
    assert _file(repo) == edited


# ---------------------------------------------------------------- F9.24 is in test_f9_blocks.py

# ---------------------------------------------------------------- F9.25, F9.26, F9.37: citation-only

def test_f9_25_a_moved_cited_line_is_applied_by_o13_and_listed(served, tmp_path: Path) -> None:
    """F9.25 (OT58): a moved cited line is citation-only: applied by O13, listed in `applied`,
    the registration's digest moved and the accept time not. F9.37: the file stays accepted."""
    lab = served()
    repo = _set_up(lab, tmp_path)
    lab.backend.advance(3600)  # an accept time moved by the write would show
    before = s.registration(repo.folder)
    old_cites = _cited(_file(repo))
    _push_lines_down(repo)
    page = lab.changes(repos.SYSTEM)
    assert page["applied"] and page["items"] == [], page
    after = s.registration(repo.folder)
    data = (repo.folder / "poisson.toml").read_bytes()
    assert after["setup_sha256"] == s.digest(data) != before["setup_sha256"]
    assert after["accepted_at"] == before["accepted_at"]
    assert _cited(data.decode("utf-8")) != old_cites
    for cite in _cited(data.decode("utf-8")):
        assert s.cite_exists(repo.folder, cite), f"{cite} does not point at a line"
    assert lab.changes(repos.SYSTEM)["applied"] == [], "the same citation was applied twice"
    plan = lab.plan(repos.SYSTEM).must_be(201).json
    assert plan["ready"] is True and (plan.get("not_ready") or {}).get("reason") != "setup_unaccepted", plan.get("not_ready")


def test_f9_25_a_renamed_cited_file_with_the_same_content_is_citation_only(served, tmp_path: Path) -> None:
    """F9.25: a cited file renamed with its content unchanged is citation-only and applied."""
    lab = served()
    repo = _set_up(lab, tmp_path)
    repo.git("mv", "agent/tools.py", "agent/shop_tools.py")
    repo.write("agent/app.py", repo.read("agent/app.py").replace("from agent.tools import", "from agent.shop_tools import"))
    page = lab.changes(repos.SYSTEM)
    assert page["applied"] and page["items"] == [], page
    assert "agent/shop_tools.py:" in _file(repo) and "agent/tools.py:" not in _file(repo)


def test_f9_25_a_change_that_also_moves_a_value_is_not_citation_only(served, tmp_path: Path) -> None:
    """F9.25: a change that moves a scenario id with its line is not
    citation-only and is not applied."""
    lab = served()
    repo = _set_up(lab, tmp_path)
    text = repo.read("scenarios/cases.jsonl")
    repo.write("scenarios/cases.jsonl", "\n" + text.replace('"order-status"', '"order-tracking"'))
    before = _file(repo)
    page = lab.changes(repos.SYSTEM)
    assert page["applied"] == [] and _file(repo) == before, page
    assert any("order-tracking" in c["hunk"] for c in page["items"]), page["items"]
    raw = [c for c in s.pending(repo.folder, None) if c["key"] == "scenarios"]
    assert raw and raw[0]["citation_only"] is False


def test_f9_26_a_file_changed_between_the_look_and_the_write_is_not_written(served, tmp_path: Path) -> None:
    """F9.26: when the file's bytes changed between the look and the citation-only write,
    nothing is written and the change is applied on the next look."""
    setup = s.lab()
    race = {"on": True}

    def racing(folder: Any, accepted: Any) -> Any:
        found = setup.pending(folder, accepted)
        if race["on"] and any(c.get("citation_only") for c in found):
            race["on"] = False
            with open(Path(folder) / "poisson.toml", "a", encoding="utf-8") as handle:
                handle.write("# a line the person added meanwhile\n")
        return found

    lab = served(engines={"propose": setup.propose, "pending": racing})
    repo = _set_up(lab, tmp_path)
    _push_lines_down(repo)
    page = lab.changes(repos.SYSTEM)
    assert page["applied"] == [], "the citation was written over the person's later bytes"
    raced = _file(repo)
    assert raced.endswith("# a line the person added meanwhile\n")
    assert _cited(raced) == _cited(raced.replace("# a line the person added meanwhile\n", "")), "something was written"
    again = lab.changes(repos.SYSTEM)
    assert again["applied"], "the change did not wait for the next look"
    assert _file(repo).endswith("# a line the person added meanwhile\n")


def test_f9_37_a_citation_only_write_leaves_the_file_accepted(served, tmp_path: Path) -> None:
    """F9.37: after O13's citation-only write, the file is accepted: digest equal, accept time
    kept, a plan on it not `setup_unaccepted`."""
    lab = served()
    repo = _set_up(lab, tmp_path)
    lab.backend.advance(3600)  # an accept time moved by the write would show
    at = s.registration(repo.folder)["accepted_at"]
    _push_lines_down(repo)
    assert lab.changes(repos.SYSTEM)["applied"]
    record = s.registration(repo.folder)
    assert record["accepted_at"] == at and record["setup_sha256"] == s.digest((repo.folder / "poisson.toml").read_bytes())
    plan = lab.plan(repos.SYSTEM).must_be(201).json
    assert (plan.get("not_ready") or {}).get("reason") != "setup_unaccepted"


# ---------------------------------------------------------------- F9.27, F9.28

def test_f9_27_a_new_scenario_file_is_one_meaning_change_and_none_after_o14(served, tmp_path: Path) -> None:
    """F9.27: a new scenario file gives one change with `alters: "meaning"`, and after O14
    the next look gives none."""
    lab = served()
    repo = _set_up(lab, tmp_path)
    repo.write("scenarios/more.jsonl", repos.scenario_lines(("late-parcel",)))
    items = lab.changes(repos.SYSTEM)["items"]
    assert len(items) == 1 and items[0]["alters"] == "meaning", items
    lab.api.post(f"/systems/{repos.SYSTEM}/setup/changes/{items[0]['id']}/accept").must_be(200)
    assert lab.changes(repos.SYSTEM)["items"] == []
    assert "late-parcel" in _file(repo)


def test_f9_27_a_new_tool_is_one_graph_change(served, tmp_path: Path) -> None:
    """F9.27: a new tool gives one change with `alters: "graph"`."""
    lab = served()
    repo = _set_up(lab, tmp_path)
    repo.write("agent/tools.py", repo.read("agent/tools.py") + "\n\ndef rebook_flight(order_id):\n    return {\"id\": order_id}\n")
    app = repo.read("agent/app.py").replace("tools=[lookup_order, issue_refund]", "tools=[lookup_order, issue_refund, rebook_flight]")
    repo.write("agent/app.py", app.replace("import issue_refund, lookup_order", "import issue_refund, lookup_order, rebook_flight"))
    items = lab.changes(repos.SYSTEM)["items"]
    assert len(items) == 1 and items[0]["alters"] == "graph", items
    assert "rebook_flight" in items[0]["hunk"]
    assert any("rebook_flight" in json.dumps(f) for f in items[0]["evidence"])


def test_f9_28_a_skip_holds_while_the_hunk_is_the_same_and_never_moves_the_basis(served, tmp_path: Path) -> None:
    """F9.28: a skipped change is absent while its hunk is the same and
    returns when the hunk differs; a skip leaves `basis.json` unchanged."""
    lab = served()
    repo = _set_up(lab, tmp_path)
    repo.write("scenarios/more.jsonl", repos.scenario_lines(("late-parcel",)))
    item = lab.changes(repos.SYSTEM)["items"][0]
    held = (repo.folder / ".poisson" / "lab" / "basis.json").read_bytes()
    lab.api.post(f"/systems/{repos.SYSTEM}/setup/changes/{item['id']}/skip").must_be(200)
    assert (repo.folder / ".poisson" / "lab" / "basis.json").read_bytes() == held
    for _ in range(2):
        assert lab.changes(repos.SYSTEM)["items"] == []
    repo.write("scenarios/more.jsonl", repos.scenario_lines(("late-parcel", "lost-parcel")))
    back = lab.changes(repos.SYSTEM)["items"]
    assert len(back) == 1 and back[0]["id"] == item["id"] and "lost-parcel" in back[0]["hunk"], back
    assert (repo.folder / ".poisson" / "lab" / "basis.json").read_bytes() == held


# ---------------------------------------------------------------- F9.29: the basis

class Renames:
    """The order of the renames the server does in this process, while `on`."""

    def __init__(self) -> None:
        self.on, self.seen = False, []
        sys.addaudithook(self._hook)

    def _hook(self, event: str, args: tuple) -> None:
        if self.on and event == "os.rename":
            try:
                self.seen.append(os.fsdecode(args[1]))
            except Exception:
                pass


RENAMES = Renames()


def test_f9_29_the_basis_holds_only_decision_keys_digests_and_times(served, tmp_path: Path) -> None:
    """F9.29: `basis.json` is `poisson.lab.basis/1`, holds only decision keys, digests and
    times, and no value from `poisson.toml`."""
    lab = served()
    repo = _set_up(lab, tmp_path)
    held = s.basis(repo.folder)
    assert held is not None and set(held) == {"schema", "keys"} and held["schema"] == s.BASIS_SCHEMA
    assert {"system.entry", "system.model", "scenarios", "outcomes"} <= set(held["keys"]), sorted(held["keys"])
    for key, entry in held["keys"].items():
        assert DECISION.match(key), key
        assert set(entry) == {"evidence_sha256", "at"} and HEX64.match(entry["evidence_sha256"]) and UTC.match(entry["at"]), entry
    blob = json.dumps(held)

    def values(value: Any) -> Any:
        if isinstance(value, dict):
            for one in value.values():
                yield from values(one)
        elif isinstance(value, list):
            for one in value:
                yield from values(one)
        elif isinstance(value, str):
            yield value

    for value in values(s.toml(_file(repo))):
        if len(value) >= 6 and value not in held["keys"] and not any(value in key for key in held["keys"]):
            assert value not in blob, f"{value!r} from poisson.toml is in basis.json"
    assert "cap" not in held["keys"]
    assert ".poisson" in str(repo.folder / ".poisson" / "lab" / "basis.json")


def test_f9_29_the_basis_is_written_after_the_files_rename(served, tmp_path: Path) -> None:
    """F9.29: inside O12 the basis is written after the setup file's rename."""
    lab = served()
    repo = repos.chat(tmp_path / repos.SYSTEM)
    name = lab.register(repo.folder)["name"]
    text = s.accepted_text(s.propose(repo.folder))
    RENAMES.seen.clear()
    RENAMES.on = True
    try:
        lab.accept(name, text).must_be(200)
    finally:
        RENAMES.on = False
    names = [Path(p).name for p in RENAMES.seen]
    assert "poisson.toml" in names and "basis.json" in names, names
    assert names.index("poisson.toml") < names.index("basis.json"), names


def test_f9_29_the_basis_moves_only_inside_o12_o14_and_o13s_citation_write(served, tmp_path: Path) -> None:
    """F9.29: O9, O13 with nothing to write, O15, O16 and O17 leave `basis.json` as it is; O14
    moves the entry of the key its hunk touches, and O13's citation write that key's."""
    lab = served()
    repo = _set_up(lab, tmp_path)
    file = repo.folder / ".poisson" / "lab" / "basis.json"
    held = file.read_bytes()
    lab.setup_of(repos.SYSTEM)
    lab.changes(repos.SYSTEM)
    lab.api.call("PUT", f"/systems/{repos.SYSTEM}/send", json_body={"send": True, "tool_names": "clear"}).must_be(200)
    repo.write("scenarios/more.jsonl", repos.scenario_lines(("late-parcel",)))
    item = lab.changes(repos.SYSTEM)["items"][0]
    lab.api.post(f"/systems/{repos.SYSTEM}/setup/changes/{item['id']}/skip").must_be(200)
    assert file.read_bytes() == held, "the basis moved outside O12, O14 and O13's write"
    before = json.loads(held)["keys"]
    lab.api.post(f"/systems/{repos.SYSTEM}/setup/changes/{item['id']}/accept").must_be(200)
    after = json.loads(file.read_bytes())["keys"]
    assert after["scenarios"] != before["scenarios"]
    assert {k: v for k, v in after.items() if k != "scenarios"} == {k: v for k, v in before.items() if k != "scenarios"}


# ---------------------------------------------------------------- F9.30: never blocks

def test_f9_30_pending_changes_never_block_a_plan_or_a_run(served, tmp_path: Path) -> None:
    """F9.30 (OT57): with pending changes, O20 builds a plan, the run goes
    ahead, and the comparison carries `setup_behind` with the count."""
    from poisson_contract_tests.tests.support import run_to_end

    lab = served()
    (lab.fixture_folder / "scenarios").mkdir(exist_ok=True)
    (lab.fixture_folder / "scenarios" / "new.jsonl").write_text(repos.scenario_lines(("late-parcel",)), encoding="utf-8")
    behind = lab.setup_of(lab.fx.system)["behind"]
    assert isinstance(behind, int) and behind >= 1, behind
    plan, job = run_to_end(lab.api, lab.fx)
    assert plan["ready"] is True and job["status"] == "done", (plan.get("not_ready"), job["status"])
    comparison = lab.api.get(f"/comparisons/{job['result']['name']}").must_be(200).json
    assert comparison["setup_behind"] == behind


def test_f9_30_behind_is_an_integer_once_the_engine_is_bound(served, tmp_path: Path) -> None:
    """F9.30: `behind` is an integer, never `null`, once the engine is bound: on O9, O6 and O7."""
    lab = served()
    _set_up(lab, tmp_path)
    for name in (repos.SYSTEM, lab.fx.system):
        assert isinstance(lab.setup_of(name)["behind"], int)
        assert isinstance(lab.api.get(f"/systems/{name}").must_be(200).json["setup_behind"], int)
    assert all(isinstance(one["setup_behind"], int) for one in lab.api.items("/systems"))


def test_f9_30_poisson_up_binds_the_two_engines(served, tmp_path: Path) -> None:
    """`poisson up`'s own server process binds `propose` and `pending`: a system it
    registers has an integer `behind`, and a propose job ends `done` with its proposal."""
    lab = served()
    home = tmp_path / "home-up"
    repo = repos.chat(tmp_path / "up" / repos.SYSTEM)
    with socket.socket() as one:
        one.bind(("127.0.0.1", 0))
        port = one.getsockname()[1]
    env = lab.environ({"POISSON_LAB_HOME": str(home)})
    up = s.poisson("up", "--port", str(port), env=env, cwd=repo.folder)
    try:
        assert up.returncode == 0, up.stdout + up.stderr
        from poisson_contract_tests.wire import Api
        from poisson_contract_tests.tests.support import wait

        token = (home / "service.token").read_text(encoding="utf-8").strip()
        install = (home / "install").read_text(encoding="utf-8").strip()
        api = Api(f"http://127.0.0.1:{port}/api/v1", token, install)
        made = api.post("/systems", {"dir": str(repo.folder)})
        assert made.status in (200, 201), made.text
        name = made.json["name"]
        job = wait(api, api.post(f"/systems/{name}/setup/proposals").must_be(202).json["name"])
        assert job["status"] == "done" and job["result"]["proposal"]["schema"] == s.PROPOSAL_SCHEMA, job
        assert job["result"]["proposal"] == s.propose(repo.folder)
        assert (home / "jobs" / job["name"] / "proposal.json").is_file()
        api.call("PUT", f"/systems/{name}/setup", json_body={"text": s.accepted_text(job["result"]["proposal"])}).must_be(200)
        assert isinstance(api.get(f"/systems/{name}/setup").must_be(200).json["behind"], int)
    finally:
        s.poisson("down", env=env, cwd=repo.folder)


# ---------------------------------------------------------------- F9.42: O17 keeps the file accepted

def test_f9_42_o17_moves_the_digest_and_not_the_accept_time(served, tmp_path: Path) -> None:
    """F9.42 (C4): after O17 changes `send`, the registration's digest
    equals the file's, `accepted_at` is unchanged, and a plan on it is not `setup_unaccepted`."""
    lab = served()
    repo = _set_up(lab, tmp_path)
    lab.backend.advance(3600)  # an accept time moved by the write would show
    before = s.registration(repo.folder)
    lab.api.call("PUT", f"/systems/{repos.SYSTEM}/send", json_body={"send": True, "tool_names": "clear"}).must_be(200)
    after = s.registration(repo.folder)
    assert "[cloud]" in _file(repo)
    assert after["setup_sha256"] == s.digest((repo.folder / "poisson.toml").read_bytes()) != before["setup_sha256"]
    assert after["accepted_at"] == before["accepted_at"]
    plan = lab.plan(repos.SYSTEM).must_be(201).json
    assert (plan.get("not_ready") or {}).get("reason") != "setup_unaccepted", plan.get("not_ready")


def test_f9_42_a_hand_edit_of_cloud_still_makes_the_file_unaccepted(served, tmp_path: Path) -> None:
    """F9.42: a hand edit of `[cloud]`, with no O17, makes the file unaccepted."""
    lab = served()
    repo = _set_up(lab, tmp_path)
    (repo.folder / "poisson.toml").write_text(_file(repo) + "\n[cloud]\nsend = true\ntool_names = \"clear\"\n", encoding="utf-8")
    plan = lab.plan(repos.SYSTEM).must_be(201).json
    assert plan["ready"] is False and {k: plan["not_ready"][k] for k in ("reason", "sentence")} == s.UNACCEPTED, plan["not_ready"]
