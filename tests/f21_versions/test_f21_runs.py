"""The agent version on every run the lab makes, through each of the three jobs that write runs:
a sweep (a smoke, a full run, a comparison), a fix check and an experiment (AV.1, AV.5, AV.7 to
AV.12, AV.81 to AV.83, AV.85 to AV.88, AV.90, AV.91, AV.115, AV.118, AV.119, AV.121).

Each job runs for real on the lab's own server, on a repository of the test's own. The agent
calls no model.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import f21_repos as repos
import f21_rules as rules
import measured as measure
import pytest
from f0_support import until
from f11_hosts import LocalServer
from f21_repos import CODE, PROMPT, put
from f21_world import World, digest_of, kept, none_for, said

from poisson_labs.server import _measured, _result

BOTH = ["one", "two"]
FAILS = {"one": "say no", "two": "say ok"}


def expected(world: World, code: Any = CODE, **more: Any) -> dict[str, Any]:
    assert world.desk is not None
    return rules.expected(world.top, world.desk.doc, code, (world.desk.path(PROMPT),), **more)


def full(world: World, scenarios: list[str] | None = None) -> dict[str, Any]:
    return world.full_run(BOTH if scenarios is None else scenarios)


# ---------------------------------------------------------------- the three jobs


@pytest.fixture(scope="module")
def three(shared: Any) -> Iterator[Any]:
    """One repository of two commits, and a job of each kind on it: the older commit greets another
    way, and the folder holds an edit nobody committed."""
    world = shared(steps=FAILS)
    old, wanted = world.desk.head(), {"old": rules.digest(expected(world))}
    world.edits("desk/words.py", "# the second commit\n")
    world.desk.commit()
    world.edits("desk/words.py", "# not committed\n")
    wanted["now"] = rules.digest(expected(world))
    wanted["swapped"] = rules.digest(expected(world, model=repos.OTHER_MODEL))
    records: dict[str, dict[str, Any]] = {"smoke": world.smoke("one"), "full run": full(world)}
    for name, arm in (("comparison of the folder", {"kind": "working_tree"}), ("comparison of a commit", {"kind": "ref", "ref": old}),
                      ("comparison of a model", {"kind": "model", "model": repos.OTHER_MODEL})):
        records[name] = world.records(world.job_of("compare", arm=arm, scenarios=BOTH)["name"])[-1]
    fix = world.job_of("fix", failing_from=records["full run"]["name"], base=old, max_mde="0.10")
    records["fix, old side"], records["fix, new side"] = world.records(fix["name"])
    job = world.job_of("experiment", arms={"a": {"kind": "working_tree"}, "b": {"kind": "ref", "ref": old}}, scenarios=BOTH, max_mde="0.10")
    records["experiment, side a"], records["experiment, side b"] = world.records(job["name"])
    yield SimpleNamespace(world=world, records=records, wanted=wanted)


SIDES = {"smoke": "now", "full run": "now", "comparison of the folder": "now", "comparison of a commit": "old", "comparison of a model": "swapped",
         "fix, old side": "old", "fix, new side": "now", "experiment, side a": "now", "experiment, side b": "old"}


@pytest.mark.parametrize("run", SIDES)
def test_av_88_every_job_keeps_the_whole_identity(three: Any, run: str) -> None:
    """AV.12 and AV.88: a run of each job keeps the identity of the files it ran, worked out when it
    started: a commit's for a side on a commit, the folder's as it stood for the others."""
    held = kept(three.world, three.records[run])
    assert held["digest"] == three.wanted[SIDES[run]]
    assert set(held) == {"digest", "identity", "measured_with", "declared", "at_commit"}
    assert held["declared"] == {"version": None, "parent": None}
    scenarios = measure.digests(three.world.folder)
    assert set(held["measured_with"]) == {"rules", "scenarios"}
    assert re.fullmatch("[0-9a-f]{64}", held["measured_with"]["rules"])
    ran = {row["config"]["scenario"] for row in three.world.stored(three.records[run]["prove"]["run_id"])}
    assert ran and held["measured_with"]["scenarios"] == {name: scenarios[name] for name in ran}


def test_av_88_one_measuring_side(three: Any) -> None:
    """AV.88: every run of one setup file was measured with the same rules."""
    assert len({kept(three.world, record)["measured_with"]["rules"] for record in three.records.values()}) == 1


def test_av_5_a_model_arms_version_names_the_arms_model(three: Any) -> None:
    """AV.5: under a model arm the version's model is the arm's, its setup is the setup's own, and the
    agent was imported with the arm's model."""
    before, after = (kept(three.world, three.records[name])["identity"] for name in ("full run", "comparison of a model"))
    assert rules.moved(before, after) == {"models"}
    assert after["models"] == {"agent": repos.OTHER_MODEL}
    assert repos.OTHER_MODEL in {line["model_at_import"] for line in three.world.saw("ran")}


def test_av_88_a_run_cannot_be_kept_without_one(tmp_path: Path) -> None:
    """AV.88: a run's entry cannot be made of what a start holds today, with no version in it."""
    said_of_it = {"name": "a-run", "role": "smoke", "prove_run": "prove-run-1", "core_sha256": None, "arm": None, "spent_usd": "0"}
    with pytest.raises((TypeError, AttributeError)):
        _measured.kept(_measured.Start(None, {}), None, tmp_path / "sweep.json", **said_of_it)  # type: ignore[arg-type, call-arg, unused-ignore]


def test_av_5_a_local_models_version(worlds: Any) -> None:
    """AV.5: under a local arm the version's model is `local:` and the model's name."""
    local = LocalServer("llama3.2:latest")
    try:
        world = worlds()
        world._setenv("OLLAMA_HOST", f"127.0.0.1:{local.port}")
        full(world)
        job = world.job_of("compare", arm={"kind": "local", "model": "llama3.2:latest"}, scenarios=BOTH)
        held = kept(world, world.records(job["name"])[-1])
        assert held["identity"] == expected(world, model="local:llama3.2:latest")
    finally:
        local.close()


# ---------------------------------------------------------------- one version, or two


def test_av_7_uncommitted_edits_and_their_commit(worlds: Any) -> None:
    """AV.7: a run on edits nobody committed and a run after those bytes are committed are one
    version, seen at both commits: at the first with edits, at the second clean."""
    world = worlds()
    first = world.desk.head()
    clean = kept(world, world.smoke())
    world.edits("desk/words.py", "# an edit\n")
    edited = kept(world, world.smoke())
    second = world.desk.commit()
    committed = kept(world, world.smoke())
    assert clean["digest"] != edited["digest"] == committed["digest"]
    assert [one["at_commit"] for one in (clean, edited, committed)] == [True, False, True]
    seen = world.version(rules.id_of(edited["digest"]))["commits"]
    assert {(one["sha"], one["dirty"]) for one in seen} == {(first, True), (second, False)}
    assert {(one["sha"], one["dirty"]) for one in world.version(rules.id_of(clean["digest"]))["commits"]} == {(first, False)}


def test_av_8_what_leaves_the_agent_as_it_was(worlds: Any) -> None:
    """AV.8: a commit of a file no part names, a new scenario, another cap and a rebase that leaves the
    files as they were are each followed by a run of the version the last run was."""
    world = worlds()
    first = digest_of(world, world.smoke())
    base = world.desk.head()
    put(world.top, repos.NOBODYS, "Another line nobody named.\n")
    world.desk.commit()
    assert digest_of(world, world.smoke()) == first, "a commit of a file no part names"
    world.says(three="say ok")
    assert digest_of(world, world.smoke("three")) == first, "a new scenario"
    world.change(lambda doc: doc["cap"].update(usd=2.0))
    assert digest_of(world, world.smoke()) == first, "another cap"
    world.desk.commit()
    before = world.desk.head()
    repos.git(world.top, "checkout", "-q", "-b", "other", base)
    put(world.top, "notes/other.txt", "Another file nobody named.\n")
    world.desk.commit()
    repos.git(world.top, "rebase", "-q", "other", "main")
    assert world.desk.head() != before
    assert digest_of(world, world.smoke()) == first, "a rebase that left the agent's files as they were"


# ---------------------------------------------------------------- none, and why


def test_av_9_a_folder_that_is_no_checkout(worlds: Any) -> None:
    """AV.9: a run in a folder that is no git checkout has no version, for that reason."""
    world = worlds()
    shutil.rmtree(world.top / ".git")
    world.backend.restart()
    assert said(world.smoke()) == none_for("not_a_checkout")


def test_av_9_a_repository_nobody_named(worlds: Any) -> None:
    """AV.9 and AV.75: with no name for the checkout and two repositories in the setup, a run has no
    version. Naming the checkout afterwards gives the run none: the next one has it."""

    def two(doc: dict[str, Any]) -> None:
        doc["depends"]["billing"] = {"kind": "service", "repo": "billing", "paths": ["billing"], "tools": ["pay"], "version_from": "git",
                                     "deploys": "branch", "cited": ["billing:billing/pay.py:1"]}

    world = worlds(here=None, change=two)
    record = world.smoke()
    assert said(record) == none_for("repo_unknown")
    world.here = repos.REPO
    world.accept()
    world.backend.restart()
    kept(world, world.smoke())
    assert said(world.record(record["name"])) == none_for("repo_unknown")


def test_av_9_a_run_the_lab_did_not_start(worlds: Any) -> None:
    """AV.9: a run Prove lists that no job of the lab made has no version, though the folder holds one
    a run of the lab's had a moment ago."""
    world = worlds()
    kept(world, world.smoke())
    world.plant_run("prove-run-theirs", "2026-11-25T09:00:00Z", [{"config": {"scenario": "one"}, "outcome": "resolved", "t": 1.0}])
    world.backend.restart()
    theirs = [one for one in world.api.items(f"/systems/{world.sys}/runs") if one["prove"]["run_id"] == "prove-run-theirs"]
    assert [said(one) for one in theirs] == [none_for("not_recorded")]


# ---------------------------------------------------------------- when a version is there


def test_av_11_only_a_run_makes_one(worlds: Any) -> None:
    """AV.11, AV.21 and AV.86: asking which version the folder holds, making a plan and a tag that is
    refused make none; a run does, and it is the one that was named before it. None writes a file."""
    world = worlds()
    before = world.here_now()
    assert before["identity"] == expected(world), "the folder's version is not the one the rules give"
    assert before["agent_version"] is None and before["digest"] == rules.digest(before["identity"])
    world.planned(kind="smoke", scenarios=["one"])
    home = {path: path.read_bytes() for path in sorted(world.home.rglob("*")) if path.is_file()}
    folder = repos.snapshot(world.top)
    assert world.here_now()["agent_version"] is None
    assert world.api.items(f"/systems/{world.sys}/agent-versions") == []
    world.api.get(f"/systems/{world.sys}/tags").must_be(200)
    refused = world.api.put(f"/systems/{world.sys}/tags/v1", {"agent_version": "here"})
    assert (refused.status, refused.json["reason"]) == (409, "nothing_ran"), refused.json
    assert world.api.get(f"/systems/{world.sys}/agent-versions/{before['short']}").status == 404
    after = {path: path.read_bytes() for path in sorted(world.home.rglob("*")) if path.is_file()}
    assert after == home and repos.snapshot(world.top) == folder, "a question or a refused tag wrote a file"
    record = world.smoke()
    assert digest_of(world, record) == before["digest"]
    listed = world.api.items(f"/systems/{world.sys}/agent-versions")
    assert [one["digest"] for one in listed] == [before["digest"]]
    assert world.here_now()["agent_version"]["id"] == listed[0]["id"] == record["agent_version"]["id"]
    world.edits("desk/words.py", "# an edit\n")
    assert world.here_now()["agent_version"] is None
    assert len(world.api.items(f"/systems/{world.sys}/agent-versions")) == 1


def test_av_86_one_digest_before_during_and_in_the_record(worlds: Any) -> None:
    """AV.86 and AV.87: the digest the folder's answer gives before a run is the run's, and the one
    in the run's result record. The answer holds the document and no list of files."""
    world = worlds()
    here = world.here_now()
    assert set(here["identity"]) == rules.KEYS
    record = full(world)
    assert digest_of(world, record) == here["digest"]
    (run,) = world.result(record)["runs"]
    assert run["agent_version"] == here["digest"]


def test_av_12_a_replays_version(worlds: Any) -> None:
    """AV.12: a run that answers from recorded replies ran the folder's agent, and has its version."""
    world = worlds()
    _, recorded = world.run(kind="baseline", scenarios=BOTH, record=True)
    assert recorded["status"] == "done", world.log(recorded["name"])
    job = world.job_of("compare", arm={"kind": "replay"}, recording=recorded["name"], scenarios=BOTH)
    (first,), last = world.records(recorded["name"]), world.records(job["name"])[-1]
    assert first["name"] != last["name"]
    assert kept(world, last)["identity"] == kept(world, first)["identity"] == expected(world)


# ---------------------------------------------------------------- the result record


def test_av_87_the_list_of_what_a_record_holds_names_it() -> None:
    """AV.87: the list of a result record's fields, which a person reads before sending one, has the
    version: a string, or null."""
    kinds = {field: kind for field, kind, _, _ in _result.FIELDS}
    assert kinds.get("runs[].agent_version") == "string or null"


def test_av_87_a_result_record_holds_the_digest_or_null(worlds: Any) -> None:
    """AV.87: a result record says a run's version as 64 characters, or null with nothing of why:
    no identity, no reason and no path of a file."""
    world = worlds(steps={"one": "say ok", "two": f"read {repos.NOBODYS}"})
    has, lacks = full(world, ["one"]), full(world, ["two"])
    digest = digest_of(world, has)
    assert said(lacks) == none_for("files_not_named", repos.NOBODYS)
    for record, wanted in ((has, digest), (lacks, None)):
        result = world.result(record)
        (run,) = result["runs"]
        assert run.get("agent_version", "no such key") == wanted
        text = json.dumps(result, default=str)
        for never in ("not_versioned", "files_not_named", "agent_version_identity", "measured_with", "prompt_files", repos.NOBODYS, "words.py", "agv_"):
            assert never not in text, f"{never} is in the result record"


# ---------------------------------------------------------------- what a run was measured with


def _with_a_judge(doc: dict[str, Any]) -> None:
    doc["rule"].append({"outcome": "resolved", "when": "custom", "target": "judges.tone:ok"})


#: Edits of what the agent is measured with, each on the setup the last one left.
MEASURING: dict[str, Callable[[dict[str, Any]], Any]] = {
    "[outcomes]": lambda d: d["outcomes"].update(failure=["unresolved", "lost"]),
    "a [[rule]]": lambda d: d["rule"][0].update(value="o"),
    "a rule's scenarios": lambda d: d["rule"][0].update(scenarios=["one", "two"]),
    "another axis": lambda d: d["axes"].update(tone={"type": "categorical", "values": ["calm"], "apply": {"env": "TONE"}}),
    "[sweep] horizon": lambda d: d["sweep"].update(horizon=5),
    "[pin] date": lambda d: d.update(pin={"date": "2026-11-25"}),
    "[pin] date_symbols": lambda d: d["pin"].update(date_symbols=["desk.app:today"]),
    "[pin] date_format": lambda d: d["pin"].update(date_format="%d.%m.%Y"),
    "a judge": _with_a_judge,
}
#: Edits that are of neither side.
NEITHER: dict[str, Callable[[dict[str, Any]], Any]] = {
    "[sweep] target_id and replicates": lambda d: d["sweep"].update(target_id="another", replicates=2),
    "[cap]": lambda d: d["cap"].update(usd=2.0),
    "[capture]": lambda d: d["capture"].update(content=False),
    "[model.price]": lambda d: d["model"].update(price={"input": 1.0, "output": 2.0}),
    "a cited line": lambda d: d["depends"][repos.SYSTEM].update(cited=[f"{repos.REPO}:desk/app.py:40"]),
}


def test_av_10_the_rules_a_run_was_measured_with(worlds: Any) -> None:
    """AV.4, AV.10 and AV.85: each table of the measuring side, and a judge's own file, moves the
    rules' digest and not the version. A label, a cap or a new scenario moves neither, and leaves
    the digests of the scenarios that were there."""
    world = worlds()
    first = held = kept(world, world.smoke())
    seen = {held["measured_with"]["rules"]}
    for what, edit in MEASURING.items():
        world.change(edit)
        held = kept(world, world.smoke())
        assert held["digest"] == first["digest"], what
        assert held["measured_with"]["rules"] not in seen, f"{what} left the rules' digest as it was"
        seen.add(held["measured_with"]["rules"])
    world.edits(repos.JUDGE, "# another line\n")
    judged = kept(world, world.smoke())
    assert judged["digest"] == first["digest"] and judged["measured_with"]["rules"] not in seen
    for edit in NEITHER.values():
        world.change(edit)
    world.says(three="say ok")
    after = kept(world, world.smoke("one", "three"))
    assert (after["digest"], after["measured_with"]["rules"]) == (first["digest"], judged["measured_with"]["rules"])
    assert after["measured_with"]["scenarios"]["one"] == first["measured_with"]["scenarios"]["one"]
    assert after["measured_with"]["scenarios"] == {name: measure.digests(world.folder)[name] for name in ("one", "three")}


def test_av_4_a_conversations_own_rules(worlds: Any) -> None:
    """AV.4 and AV.10: the simulated customer's keys are the measuring side's, the turn function is the
    agent's, and `[system]`'s version and parent are kept beside the digest as the file has them."""

    def talks(doc: dict[str, Any]) -> None:
        doc["entry"] = {"kind": "conversation"}
        doc["conversation"] = {"turn_target": "turns:turn", "horizon": 2, "simuser_model": repos.MODEL, "customer_version": 1}
        doc["sweep"].update(t_unit="turns", horizon=2)
        doc["rule"] = [{"outcome": "resolved", "when": "turns_at_most", "value": 9}]
        for row in doc["scenarios"]:
            row.update(persona="A made-up person.", goal="An answer.")
        doc["system"].update(version="v3", parent="v2")

    world = worlds(change=talks, files={"turns.py": "def turn(history, message):\n    return 'ok'\n"})
    code = (*CODE, "turns.py")
    first = kept(world, world.smoke())
    assert first["identity"] == expected(world, code)
    assert first["declared"] == {"version": "v3", "parent": "v2"}
    seen = {first["measured_with"]["rules"]}
    for edit in ({"simuser_model": repos.OTHER_MODEL}, {"customer_version": 2}, {"horizon": 3}):
        world.change(lambda doc, edit=edit: (doc["conversation"].update(edit), doc["sweep"].update(horizon=doc["conversation"]["horizon"])))
        held = kept(world, world.smoke())
        assert held["digest"] == first["digest"] and held["measured_with"]["rules"] not in seen, edit
        assert held["measured_with"]["scenarios"] != first["measured_with"]["scenarios"], edit
        seen.add(held["measured_with"]["rules"])
    world.edits("turns.py", "# another line\n")
    assert kept(world, world.smoke())["identity"] == expected(world, code)
    assert expected(world, code) != first["identity"]


@pytest.mark.skipif(os.geteuid() == 0, reason="the superuser may read every file")
def test_av_10_a_scenario_whose_file_cannot_be_read(worlds: Any) -> None:
    """AV.10: a scenario whose own file cannot be read has null for its digest, never the digest of a
    scenario with no such file. The other scenario has its own."""
    world = worlds()
    before = measure.digests(world.folder)
    (world.top / repos.CASES["one"]).chmod(0)
    held = kept(world, world.smoke(*BOTH))
    assert held["measured_with"]["scenarios"] == {"one": None, "two": before["two"]}


@pytest.mark.parametrize("paths", [["desk"], []], ids=["the agent names its paths", "the agent names none"])
def test_av_83_an_edit_to_a_scenarios_own_file(worlds: Any, paths: list[str]) -> None:
    """AV.83: an edit to a scenario's file leaves the version, moves the digest of that scenario and
    of no other, and makes the two runs not measured alike, by one scenario."""
    world = worlds(change=lambda doc: doc["depends"][repos.SYSTEM].update(paths=paths))
    before = kept(world, full(world))
    put(world.top, repos.CASES["one"], '{"order": 99}\n')
    job = world.job_of("compare", arm={"kind": "working_tree"}, scenarios=BOTH)
    after = kept(world, world.records(job["name"])[-1])
    assert after["digest"] == before["digest"]
    one, two = (held["measured_with"] for held in (before, after))
    assert one["rules"] == two["rules"]
    assert (one["scenarios"]["one"] != two["scenarios"]["one"], one["scenarios"]["two"]) == (True, two["scenarios"]["two"])
    (record,) = world.version(rules.id_of(after["digest"]))["records"]
    assert (record["name"], record["measured_alike"], record["measured_differs"]) == (job["name"], False, {"rules": True, "scenarios_edited": 1})


# ---------------------------------------------------------------- a run of an earlier commit


def _another_agent(doc: dict[str, Any]) -> None:
    doc["env"] = {"DESK_TONE": "calm"}
    doc["model"]["requested"] = repos.OTHER_MODEL


@pytest.mark.parametrize("same", [True, False], ids=["the commit's own setup", "another setup"])
@pytest.mark.parametrize("place", ["", "apps/desk"], ids=["at the top", "in a folder"])
def test_av_81_a_run_of_an_earlier_commit(worlds: Any, same: bool, place: str) -> None:
    """AV.81 and AV.115: a run of an earlier commit has that commit's code and prompt files, and the
    setup and model of the file it was given. The commit is its home only when the two setup files
    are the same. A file only that commit has is in its version."""
    world = worlds(place=place, files={"desk/gone.py": "GONE = 1\n"})
    desk = world.desk
    code = tuple(desk.path(name) for name in (*CODE, "desk/gone.py"))
    put(world.top, "poisson.toml" if place else "notes/more.txt", "not = = toml\n")
    put(world.top, "desk/app.py" if place else "notes/app.py", "WHERE = 'not the system'\n")
    old = desk.commit()
    then = expected(world, code)
    (world.folder / "desk/gone.py").unlink()
    world.edits("desk/words.py", "# the second commit\n")
    world.edits(PROMPT, "Another line.\n")
    if not same:
        world.change(_another_agent)
    now = expected(world, code[:-1])
    desk.commit()
    full(world)
    record = world.records(world.job_of("compare", arm={"kind": "ref", "ref": old}, scenarios=BOTH)["name"])[-1]
    held = kept(world, record)
    assert held["identity"] == {**then, "setup": now["setup"], "models": now["models"]}
    assert (held["at_commit"], record["commit"]["sha"]) == (same, old)
    version = world.version(rules.id_of(held["digest"]), against="here")
    assert [(one["sha"], one["dirty"]) for one in version["commits"]] == [(old, not same)]
    assert (old in version["differs"]["commits"].values()) is same, version["differs"]
    if same:
        assert version["runnable"] == {"from": "commit", "commit": old, "model": None, "reason": None}
    else:
        assert version["runnable"] == {"from": None, "commit": None, "model": None, "reason": "only_uncommitted"}


def _never_added(world: World) -> None:
    put(world.folder, "desk/extra.py", "EXTRA = 1\n")


def _sparse(world: World) -> None:
    repos.git(world.top, "update-index", "--skip-worktree", "desk/table.csv")
    (world.top / "desk/table.csv").unlink()


def _overlooked(world: World) -> None:
    repos.git(world.top, "update-index", "--assume-unchanged", "desk/table.csv")
    put(world.top, "desk/table.csv", "edited\n")


def _nobodys(world: World) -> None:
    put(world.top, repos.NOBODYS, "An edit to a file nobody named.\n")


def _entry_off_the_paths(world: World) -> None:
    world.edits("desk/app.py", "# an edit\n")


def _a_scenarios(world: World) -> None:
    put(world.top, repos.CASES["one"], '{"order": 99}\n')


@pytest.mark.parametrize(("edit", "home"), [(_never_added, False), (_sparse, False), (_overlooked, False), (_nobodys, True),
                                            (_entry_off_the_paths, False), (_a_scenarios, True)],
                         ids=["a file never added", "a sparse checkout", "an edit git was told to overlook", "an edit to nobody's file",
                              "an edit to the entry, on no path", "an edit to a scenario's file"])
def test_av_82_when_the_commit_is_the_home(worlds: Any, edit: Callable[[World], None], home: bool) -> None:
    """AV.82: the commit is a version's home when it gives the version by itself, whatever git says
    of the folder: never with an edit to the agent, always with an edit outside it."""

    def lay(doc: dict[str, Any]) -> None:
        if edit is _entry_off_the_paths:
            doc["depends"][repos.SYSTEM]["paths"] = ["desk/words.py", "desk/__init__.py"]

    world = worlds(files={"desk/table.csv": "a,b\n"}, change=lay)
    sha = world.desk.head()
    clean = kept(world, world.smoke())
    assert clean["at_commit"] is True
    edit(world)
    held = kept(world, world.smoke())
    assert (held["at_commit"], held["digest"] == clean["digest"]) == (home, home)
    commits = world.version(rules.id_of(held["digest"]))["commits"]
    assert [(one["sha"], one["dirty"]) for one in commits] == [(sha, not home)]


def test_av_1_one_content_in_the_folder_its_commit_and_an_export(worlds: Any) -> None:
    """AV.1 and AV.90: files of every kind, with odd names and with lines ended both ways, give one
    version in the folder, in the commit read by itself, and in the copy a run of that commit is
    given."""
    world = worlds(files={
        ".gitattributes": "*.crlf text eol=crlf\n", "desk/page.crlf": "one\ntwo\n", "desk/a page.txt": "a", "desk/line\nbreak.txt": "b", "desk/line": "c",
        "desk/-dash.txt": "d", "desk/dash.txt": "e", 'desk/"quoted.txt"': "f", "desk/quoted.txt": "g", "desk/return.txt\r": "h",
        "desk/return.txt": "i", "desk/caf\u00e9.txt": "j", "desk/run.sh": "#!/bin/sh\n", "desk/zero.bin": "a\x00\r\n"})
    (world.top / "desk/run.sh").chmod(0o755)
    (world.top / "desk/link").symlink_to("words.py")
    (world.top / "desk/folder").symlink_to("../notes")
    sha = world.desk.commit()
    (world.top / "desk/page.crlf").unlink()
    repos.git(world.top, "checkout", "-q", "--", "desk/page.crlf")
    assert (world.top / "desk/page.crlf").read_bytes() == b"one\r\ntwo\r\n", "git wrote no other line endings here"
    code = [path for path in repos.git(world.top, "ls-files", "-z", "desk").split("\0") if path]
    assert len(code) == len(CODE) + 15
    held = kept(world, full(world))
    assert held["identity"] == expected(world, code)
    assert held["at_commit"] is True, "the commit read by itself gives another version"
    job = world.job_of("compare", arm={"kind": "ref", "ref": sha}, scenarios=BOTH)
    assert kept(world, world.records(job["name"])[-1])["identity"] == held["identity"], "the commit's copy gives another version"


# ---------------------------------------------------------------- git, or the disk, fails


def test_av_91_a_run_goes_on_when_git_fails(worlds: Any) -> None:
    """AV.91: with git failing as the files are listed, the run ends as it would and says it has no
    version for that reason. What else its record says is as it was."""
    world = worlds()
    good = world.smoke()
    kept(world, good)
    fails = world.notes / "git-fails"
    shim = (world.tools.bin / "git").read_text(encoding="utf-8")
    world._command("git", shim.split("\n", 1)[1].replace("GIT_ALLOW_PROTOCOL=file;", (
        f'if [ -f "{fails}" ]; then for a in "$@"; do if [ "$a" = ls-files ]; then case " $* " in *poisson.toml*) ;; *) exit 128;; esac; fi; done; fi\n'
        "GIT_ALLOW_PROTOCOL=file;"), 1))
    plan = world.planned(kind="smoke", scenarios=["one"])
    fails.write_text("")
    job = world.wait(world.start(plan["name"]).must_be(202).json["name"])
    fails.unlink()
    assert job["status"] == "done", world.log(job["name"])
    (record,) = world.records(job["name"])
    assert said(record) == none_for("files_not_read")
    for key in ("role", "commit", "setup_sha256", "pinned_date", "repos", "repeats", "episodes"):
        assert record[key] == good[key], key


# ---------------------------------------------------------------- a save while a run goes on


def _saves(path: str, text: str | None = None) -> Callable[[World], None]:
    def save(world: World) -> None:
        if text is None:
            (world.folder / path).unlink()
        else:
            put(world.folder, path, text)
    return save


def _saves_the_setup(world: World) -> None:
    put(world.folder, "poisson.toml", (world.folder / "poisson.toml").read_text(encoding="utf-8") + "# a comment\n")


#: What is saved while the agent waits, and the file the run's record then names.
SAVED: dict[str, tuple[Callable[[World], None], str]] = {
    "a file imported already": (_saves("desk/words.py", "HELLO = 'later'\n"), "desk/words.py"),
    "a file imported after": (_saves("desk/late.py", "SAID = 'later'\n"), "desk/late.py"),
    "a prompt file": (_saves(PROMPT, "Another greeting.\n"), PROMPT),
    "a file that is gone": (_saves("desk/words.py"), "desk/words.py"),
    "the setup file": (_saves_the_setup, "poisson.toml"),
}


def while_waiting(world: World, save: Callable[[World], None], **run: Any) -> list[dict[str, Any]]:
    """Run a job whose agent waits, save, and let it go on: the records of its runs."""
    name = world.started(**({"kind": "smoke", "scenarios": ["one"]} | run))
    until(lambda: world.saw("waiting"), 60)
    save(world)
    (world.notes / "go").write_text("")
    job = world.ended(name)
    assert job["status"] == "done", world.log(name)
    return world.records(name)


@pytest.mark.parametrize("what", SAVED)
def test_av_118_a_save_while_a_run_goes_on(worlds: Any, what: str) -> None:
    """AV.118: a covered file or the setup file saved after the version was worked out, or gone,
    costs the run its version and is named, whichever bytes the agent had."""
    world = worlds(steps={"one": "wait go; load desk.late", "two": "say ok"}, files={"desk/late.py": "SAID = 'at first'\n"})
    kept(world, world.smoke("two"))
    save, named = SAVED[what]
    (record,) = while_waiting(world, save)
    assert said(record) == none_for("version_changed", named)
    entry = world.entry(record)
    assert entry["agent_version"] is None and entry["not_versioned"] == "version_changed"


def test_av_118_what_a_run_made_and_what_it_was_measured_with(worlds: Any) -> None:
    """AV.118: a file the run made in a covered folder takes no version away. A save to a scenario's
    own file, or to a judge's, leaves the version and makes that digest null."""
    world = worlds(steps={"one": "wait go; make desk/made.txt", "two": "say ok"}, change=_with_a_judge)
    wanted, before = expected(world), measure.digests(world.folder)

    def save(held: World) -> None:
        put(held.top, repos.CASES["one"], '{"order": 99}\n')
        put(held.top, repos.JUDGE, repos.FILES[repos.JUDGE] + "# another line\n")

    (record,) = while_waiting(world, save, scenarios=BOTH)
    assert (world.top / "desk/made.txt").is_file()
    held = kept(world, record)
    assert held["identity"] == wanted
    assert held["measured_with"] == {"rules": None, "scenarios": {"one": None, "two": before["two"]}}


@pytest.mark.parametrize("kind", ["fix", "experiment"])
def test_av_118_in_a_job_of_two_sides(worlds: Any, kind: str) -> None:
    """AV.88 and AV.118: a fix check and an experiment work out each side's version as that side
    starts, and read it again as it ends. A save while the folder's side runs costs that side its
    version, and leaves the side on a commit the one it had."""
    world = worlds(steps={"one": "wait go; say no"})
    old, wanted = world.desk.head(), rules.digest(expected(world))
    world.edits("desk/words.py", "# the second commit\n")
    world.desk.commit()
    sides = {"arms": {"a": {"kind": "ref", "ref": old}, "b": {"kind": "working_tree"}}, "scenarios": ["one"]}
    if kind == "fix":
        first = world.started(kind="baseline", scenarios=["one"])
        _feed(world, first, lambda: None)
        sides = {"failing_from": world.records(first)[0]["name"], "base": old}
    world.measure({"kind": "baseline", "scenarios": ["one"]})          # so an experiment's plan is priced
    job = world.started(kind=kind, max_mde="0.10", **sides)
    _feed(world, job, lambda: world.edits("desk/words.py", "# saved as the run went on\n"))
    before, after = world.records(job)
    assert digest_of(world, before) == wanted
    assert said(after) == none_for("version_changed", "desk/words.py")


def _feed(world: World, job: str, save: Callable[[], None]) -> None:
    """Let each conversation of a job go on as it comes to wait, with one save as the first one of
    the folder's side waits."""
    given, saved = len(world.saw("waiting")), False
    until(lambda: len(world.saw("waiting")) > given, 60)
    while world.job(job)["status"] not in ("done", "stopped", "failed"):
        waiting = world.saw("waiting")[given:]
        for line in waiting:
            if not saved and os.path.realpath(line["file"]).startswith(os.path.realpath(world.top) + os.sep):
                save()
                saved = True
            (world.notes / "go").write_text("")
            given += 1
    assert world.job(job)["status"] == "done", world.log(job)
    assert saved, "the folder's side never came to wait"


# ---------------------------------------------------------------- which file runs


@pytest.mark.parametrize("before", [(), ("",), ("src",), ("", "src")], ids=["neither", "the top", "src", "the top, then src"])
def test_av_119_the_entry_that_runs_is_the_versions(worlds: Any, before: tuple[str, ...]) -> None:
    """AV.119: with `main.py` and `src/main.py` and `src` named first by the setup, the run's entry is
    `src/main.py`, whichever of the two folders was on Python's path before."""
    agent = "import json\nimport os\n\n\ndef answer(message):\n    with open(os.environ['F21_SEEN'], 'a') as out:\n" \
            "        out.write(json.dumps({'what': 'entry', 'file': os.path.abspath(__file__)}) + '\\n')\n    return 'ok'\n"

    def lay(doc: dict[str, Any]) -> None:
        doc["entry"].update(target="main:answer", pythonpath=["src"])
        doc["depends"][repos.SYSTEM]["paths"] = ["main.py", "src"]

    world = worlds(files={"main.py": agent, "src/main.py": agent}, change=lay)
    world.python = [world.top / folder if folder else world.top for folder in before]
    world.put_prove()
    record = world.smoke()
    (ran,) = {os.path.relpath(os.path.realpath(line["file"]), os.path.realpath(world.top)) for line in world.saw("entry")}
    assert ran == "src/main.py"
    assert kept(world, record)["identity"] == expected(world, ("main.py", "src/main.py"))


# ---------------------------------------------------------------- git's own ways of saying otherwise


def test_av_121_a_local_replacement_changes_no_run(worlds: Any) -> None:
    """AV.121: a replacement kept on this machine changes neither what a run of a commit is given, nor
    its version, nor that the commit is the version's home."""
    world = worlds()
    sha = world.desk.head()
    real = repos.git(world.top, "rev-parse", "HEAD:desk/words.py").strip()
    other = subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=world.top, input=b"HELLO = 'replaced'\n", capture_output=True, check=True)
    repos.git(world.top, "replace", real, other.stdout.decode().strip())
    first = full(world)
    job = world.job_of("compare", arm={"kind": "ref", "ref": sha}, scenarios=BOTH)
    assert {line["words"] for line in world.saw("ran")} == {"hello"}, "a run of the commit was given the replacement"
    held = [kept(world, record) for record in (first, world.records(job["name"])[-1])]
    assert [(one["identity"], one["at_commit"]) for one in held] == [(expected(world), True)] * 2


def test_av_121_a_checkout_with_a_submodule(worlds: Any) -> None:
    """AV.121: a clean checkout with a submodule has its commit as its home. The lab makes no copy of
    such a commit, so once the folder holds another version it cannot be run again."""
    world = worlds()
    library = world.person / "library"
    repos.f22_repository(library, {"mark.py": "MARK = 1\n"})
    repos.git(world.top, "submodule", "add", "-q", str(library), "desk/vendored")
    sha = world.desk.commit()
    held = kept(world, world.smoke())
    assert held["identity"] == expected(world, (*CODE, "desk/vendored/mark.py"))
    assert held["at_commit"] is True
    world.edits("desk/words.py", "# an edit\n")
    version = world.version(rules.id_of(held["digest"]))
    assert [(one["sha"], one["dirty"]) for one in version["commits"]] == [(sha, False)]
    assert version["runnable"] == {"from": None, "commit": None, "model": None, "reason": "commit_not_exported"}

