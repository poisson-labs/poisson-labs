"""The planted change (KD.22 to KD.25). Lanes G, C and S.

The lab writes one source file in its whole life: the demo's patch, into the demo copy it laid
down itself, once, when the first baseline is done and the tree is clean. These tests hold when
it is applied, that it is said, that it is applied once, and that it is applied nowhere else.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

import pytest

import f11_format as fmt
import kd_support as s
import kd_wheel as w
import kd_world as kw

SECOND = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


def with_the_patch(demo: Any, tmp: Path) -> dict[str, str]:
    """`repo/` with `change/`'s patch applied, as a tree of digests."""
    copy = tmp / "repo-with-the-patch"
    shutil.copytree(demo.root / "repo", copy)
    subprocess.run(["git", "apply", str(w.patch_of(demo.root))], cwd=str(copy), check=True,
                   env={"PATH": __import__("os").environ["PATH"], "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"})
    return s.tree(copy)


def working_tree(world: Any) -> dict[str, str]:
    return s.tree(world.folder, skip=(".git", ".poisson", "prove-runs"))


def porcelain(world: Any) -> str:
    return world.git("status", "--porcelain", "--untracked-files=all")


# ---------------------------------------------------------------- KD.22

@pytest.mark.git
def test_kd_22_until_the_first_baseline_is_done_the_tree_is_clean_and_equal_to_repo(world: Any, fixture_demo: Any) -> None:
    """KD.22: when the demo is laid down, after the one conversation, after
    a baseline is planned, and while the baseline runs, the working tree is clean and equal to
    `repo/`, and `change_applied_at` is `null`. The baseline measures the demo as committed."""
    s.lab(s.DEMO)
    shipped = s.tree(fixture_demo.root / "repo")
    world.lay()

    def as_shipped(when: str) -> None:
        assert porcelain(world) == "", f"{when}: {porcelain(world)!r}"
        assert working_tree(world) == shipped, f"{when}: the tree is not repo/"
        assert world.record()["change_applied_at"] is None, when

    as_shipped("laid down")
    world.done("smoke")
    as_shipped("after the one conversation")
    world.how(delay_ms=500)
    plan = world.planned("baseline")
    as_shipped("a baseline planned")
    job = world.start(plan["name"]).must_be(202).json
    s.until(lambda: (world.job(job["name"])["progress"]["episodes_done"] or 0) >= 1, 60)
    seen = 0
    while world.job(job["name"])["status"] == "running" and seen < 3:
        as_shipped("while the baseline runs")
        seen += 1
        time.sleep(0.3)
    assert seen >= 1, "the baseline ended before it could be looked at"
    assert world.wait(job["name"])["status"] == "done"
    # and every conversation of that baseline was the baseline's: its own tapes, no miss
    assert world.replay(job["name"])["misses"] == []
    assert {fmt.tape_name(r["config_hash"], r["seed"]) for r in world.rows(job["name"])} == set(kw.tape_names(fixture_demo.root / "tapes" / "base"))


@pytest.mark.git
def test_kd_22_after_it_the_tree_differs_from_the_commit_by_exactly_the_patch(world: Any, fixture_demo: Any, tmp_path: Path) -> None:
    """KD.22: after the first baseline is `done` the working tree is `repo/` with the patch
    applied and nothing else; `change_applied_at` is set; nothing is committed, staged or
    stashed; and the lab reverts nothing later."""
    s.lab(s.DEMO)
    world.lay()
    head = world.git("rev-parse", "HEAD")
    world.done("baseline")
    change = fixture_demo.manifest["change"]

    def exactly_the_patch(when: str) -> None:
        assert working_tree(world) == with_the_patch(fixture_demo, tmp_path / when.replace(" ", "-")), when
        assert porcelain(world) == f" M {change['file']}\n", f"{when}: {porcelain(world)!r}"
        assert world.git("diff", "--cached", "--name-only") == "", f"{when}: something is staged"
        assert world.git("rev-parse", "HEAD") == head and world.git("rev-list", "--count", "HEAD").strip() == "1", f"{when}: something was committed"
        assert world.git("stash", "list") == "", f"{when}: something was stashed"

    exactly_the_patch("after the baseline")
    record = world.record()
    assert SECOND.match(str(record["change_applied_at"])), record
    assert {k: record[k] for k in ("schema", "demo", "version")} == {"schema": s.RECORD_SCHEMA, "demo": fixture_demo.manifest["system"],
                                                                     "version": fixture_demo.version}
    world.done("compare")
    exactly_the_patch("after the comparison")
    assert world.record()["change_applied_at"] == record["change_applied_at"]


# ---------------------------------------------------------------- KD.23

def changes_page_is_served(world: Any) -> list[Any]:
    """What the Changes page asks the server for, answered as the dashboard is answered: the
    system (O7) and the working tree's downstream answer in brief (O19)."""
    system = world.as_dashboard("GET", f"/systems/{world.sys}")
    brief = world.as_dashboard("POST", f"/systems/{world.sys}/downstream", {"ask": "working_tree", "brief": True})
    assert system.status == 200, system.text
    return [system.json, brief.json if brief.status == 200 else None]


@pytest.mark.chat
def test_kd_23_the_changes_row_is_served_the_label_and_the_file(world: Any, fixture_demo: Any) -> None:
    """KD.23: after the patch, what the Changes page is served names the edit's label and its
    file as data, from the demo record; before the baseline it names neither, and once a
    comparison is measured it does so no longer. The page's own script holds the row's words,
    "edited by the demo" (drawing them is left to the dashboard's own tests)."""
    s.lab(s.DEMO)
    change = fixture_demo.manifest["change"]
    world.lay()
    assert not fmt.holds(changes_page_is_served(world), change["label"])
    world.done("baseline")
    served = changes_page_is_served(world)
    assert change["label"] in list(fmt.strings(served)) and change["file"] in list(fmt.strings(served)), served
    scripts = Path(s.lab().__file__).resolve().parent / "dashboard"
    assert [p.name for p in sorted(scripts.glob("*.js")) if s.EDITED_BY_THE_DEMO in p.read_text(encoding="utf-8")], \
        f'no script of the dashboard holds "{s.EDITED_BY_THE_DEMO}"'
    world.done("compare")
    assert not fmt.holds(changes_page_is_served(world), change["label"]), "the row is still marked after a comparison was measured"


@pytest.mark.chat
def test_kd_23_the_chat_says_the_one_line_after_the_baselines_answer(worlds: Any, fixture_demo: Any, tmp_path: Path) -> None:
    """KD.23: the chat, at a terminal, prints "The demo has now made one edit for you to
    measure: {label}, in {file}." once, after the baseline's `y` and its answer, with the label
    and the file of the demo record as data: a demo whose label is other words gets those words."""
    s.lab(s.DEMO)
    label = "Refund wording: 100% of desk cases [v2] & more"
    source = tmp_path / "other-label"
    shutil.copytree(w.FIXTURE, source)
    (source / w.PACKAGE / "change" / "LABEL").write_text(label + "\n", encoding="utf-8")
    manifest = source / w.PACKAGE / "demo.json"
    manifest.write_text(manifest.read_text(encoding="utf-8").replace(fixture_demo.manifest["change"]["label"], label), encoding="utf-8")
    world = worlds(demo=w.build(tmp_path / "other-wheel", source=source, version=fixture_demo.version))
    world.lay()
    line = s.MADE_EDIT.format(label=label, file=fixture_demo.manifest["change"]["file"])
    term = world.terminal()
    try:
        term.type("/plan baseline")
        assert term.until(s.RUN_IT, 60), term.text
        asked = len(term.flat)
        assert line not in term.flat, "the line is said before the baseline has run"
        term.type("y")
        assert term.until(line, 120, after=asked), term.text[-1500:]
        term.type("/exit")
    finally:
        term.end(30)
    assert term.flat.count(line) == 1, term.flat
    assert world.record()["change_applied_at"] is not None
    # in script mode nothing runs, and nothing is said
    again = world.chat("/plan baseline", "y")
    assert line not in re.sub(r"\s+", " ", again)


# ---------------------------------------------------------------- KD.24

@pytest.mark.git
def test_kd_24_the_patch_is_applied_at_most_once(world: Any, fixture_demo: Any, tmp_path: Path) -> None:
    """KD.24: a second baseline leaves the tree as it was, and so does a
    third after the person has undone the edit with git: the patch is never applied again."""
    s.lab(s.DEMO)
    world.lay()
    world.done("baseline")
    applied = world.record()["change_applied_at"]
    patched = with_the_patch(fixture_demo, tmp_path)
    assert working_tree(world) == patched
    world.done("baseline")
    assert working_tree(world) == patched and world.record()["change_applied_at"] == applied
    assert porcelain(world) == f" M {fixture_demo.manifest['change']['file']}\n"
    world.git("checkout", "--", ".")                              # the person undoes the edit
    assert porcelain(world) == ""
    world.done("baseline")
    assert porcelain(world) == "", "the patch was applied again after the person undid it"
    assert working_tree(world) == s.tree(fixture_demo.root / "repo") and world.record()["change_applied_at"] == applied


@pytest.mark.git
@pytest.mark.parametrize("dirty", ["the setup file changed and accepted", "a file of the person's own, made while it ran"])
def test_kd_24_with_the_tree_not_clean_nothing_is_applied(world: Any, fixture_demo: Any, dirty: str) -> None:
    """KD.24: with the tree not clean when the first baseline ends, the patch is not
    applied and `change_applied_at` stays `null`; what the chat reads names the patch's path in
    the installed wheel and the one command that applies it."""
    s.lab(s.DEMO)
    world.lay()
    if dirty.startswith("the setup file"):
        world.edit_setup("usd = 5.00", "usd = 4.00")              # reaches no request: the baseline still replays
        plan, job = world.done("baseline")
    else:
        world.how(delay_ms=400)
        plan = world.planned("baseline")
        assert plan["ready"] is True, plan["not_ready"]
        job = world.start(plan["name"]).must_be(202).json
        s.until(lambda: (world.job(job["name"])["progress"]["episodes_done"] or 0) >= 1, 60)
        (world.folder / "my-notes.txt").write_text("the person's own\n", encoding="utf-8")
        job = world.wait(job["name"])
        assert job["status"] == "done", (job, world.log(job["name"]))
    before = porcelain(world)
    assert before != ""
    assert s.sha256(world.folder / fixture_demo.manifest["change"]["file"]) == s.sha256(fixture_demo.root / "repo" / fixture_demo.manifest["change"]["file"])
    assert world.record()["change_applied_at"] is None
    patch = str(w.patch_of(fixture_demo.root))
    said = [world.system(), world.log(job["name"]), world.job(job["name"])]
    assert any(patch in text for text in fmt.strings(said)), "the patch's path is not said"
    assert any("git apply" in text and patch in text for text in fmt.strings(said)), "the one command that applies it is not said"
    assert not fmt.holds(said, s.MADE_EDIT.split(":")[0]), "the edit is said to have been made"
    # the command given does what it says, by the person's own hand
    if not dirty.startswith("the setup file"):
        (world.folder / "my-notes.txt").unlink()
    world.git("apply", patch)
    assert fixture_demo.manifest["change"]["file"] in porcelain(world)


@pytest.mark.chat
def test_kd_24_the_chat_prints_the_patchs_path_and_the_command(world: Any, fixture_demo: Any) -> None:
    """KD.24: with the tree not clean at the first baseline's end, the chat prints the patch's
    path and the command that applies it, and not the line that says the edit was made."""
    s.lab(s.DEMO)
    world.lay()
    world.edit_setup("usd = 5.00", "usd = 4.00")
    patch = str(w.patch_of(fixture_demo.root))
    term = world.terminal()
    try:
        term.type("/plan baseline")
        assert term.until(s.RUN_IT, 60), term.text
        asked = len(term.flat)
        term.type("y")
        assert term.until(re.compile(r"git apply \S*" + re.escape(Path(patch).name)), 120, after=asked), term.text[-1500:]
        term.type("/exit")
    finally:
        term.end(30)
    flat = term.flat.replace(" ", "")
    assert patch.replace(" ", "") in flat, term.text[-1500:]
    assert s.MADE_EDIT.split(":")[0] not in term.flat
    assert world.record()["change_applied_at"] is None


# ---------------------------------------------------------------- KD.25

def outside_the_store(folder: Path) -> dict[str, str]:
    return s.tree(folder, skip=(".poisson", "prove-runs", ".git"))


@pytest.mark.server
@pytest.mark.parametrize("record", ["no record", "a record of another schema", "a record naming a demo that is not installed"])
def test_kd_25_no_job_on_a_system_that_is_not_the_demo_changes_a_file(world: Any, fixture_demo: Any, record: str) -> None:
    """KD.25: a system with the demo's own code and no
    `poisson.lab.demo/1` record that names the installed demo. Its one
    conversation, its baseline and a comparison each run live (against a scripted provider on
    loopback, at $0) to `done`, and none changes a file outside the Prove store and `.poisson/`."""
    s.lab(s.DEMO)
    system, folder, provider = world.plain_system()
    planted = {"a record of another schema": {"schema": "poisson.lab.demo/0", "demo": fixture_demo.manifest["system"], "version": fixture_demo.version},
               "a record naming a demo that is not installed": {"schema": s.RECORD_SCHEMA, "demo": "some-other-demo", "version": fixture_demo.version}}
    if record in planted:
        (folder / ".poisson" / "lab" / "demo.json").write_text(__import__("json").dumps({**planted[record], "change_applied_at": None}), encoding="utf-8")
    before, status = outside_the_store(folder), s.git(folder, "status", "--porcelain", "--untracked-files=all")
    for kind in ("smoke", "baseline", "compare"):
        plan, job = world.run_on(system, kind)
        assert job["status"] == "done", (kind, job, [i["line"] for i in world.api.items(f"/jobs/{kw.q(job['name'])}/log")])
        assert s.REPLAYS not in list(fmt.strings(plan)), f"{kind}: a system that is not the demo is said to replay"
        assert outside_the_store(folder) == before, f"{kind}: {s.moved(before, outside_the_store(folder))}"
        assert s.git(folder, "status", "--porcelain", "--untracked-files=all") == status, kind
    assert provider.count() > 0, "the runs did not reach the system's own provider: they were not live"
    if record in planted:
        held = s.read_json(folder / ".poisson" / "lab" / "demo.json")
        assert held["change_applied_at"] is None


@pytest.mark.server
def test_kd_25_in_a_folder_of_another_version_of_the_demo_no_job_is_made(world: Any, fixture_demo: Any) -> None:
    """KD.25: the same system with a record that names the installed demo at another version. It was
    the demo, and its replies are not on this machine: no plan of it is ready and none starts, its
    provider is never called, and no file changes."""
    s.lab(s.DEMO)
    system, folder, provider = world.plain_system()
    (folder / ".poisson" / "lab" / "demo.json").write_text(__import__("json").dumps(
        {"schema": s.RECORD_SCHEMA, "demo": fixture_demo.manifest["system"], "version": "0.0.0.dev9", "change_applied_at": None}), encoding="utf-8")
    before = s.tree(folder)
    for kind in ("smoke", "baseline", "compare"):
        plan = world.api.post(f"/systems/{kw.q(system)}/plans", {"kind": kind, "where": "this_machine", "cap_usd": "5.00"}).must_be(201).json
        assert plan["ready"] is False and plan["not_ready"]["reason"] == "no_recording", (kind, plan["not_ready"])
        started = world.start(plan["name"])
        assert started.status == 409 and started.json["reason"] == "not_ready", (kind, started.status, started.json)
        assert s.tree(folder) == before, f"{kind}: {s.moved(before, s.tree(folder))}"
    assert provider.count() == 0 and world.api.items("/jobs") == []


@pytest.mark.server
def test_kd_25_the_demo_with_its_record_removed_is_an_ordinary_system(world: Any) -> None:
    """KD.25: with the demo record removed the folder is an ordinary system. Its plan does
    not replay: it says nothing of recorded replies and its key check names the model's key as
    not found. No conversation of it was ever measured, and that is said before a missing key:
    the plan is not ready for `not_measured` and cannot be started. No baseline of it applies
    the patch."""
    s.lab(s.DEMO)
    world.lay()
    (world.folder / ".poisson" / "lab" / "demo.json").unlink()
    with s.network_raises() as left:
        plan = world.planned("baseline")
        assert s.REPLAYS not in list(fmt.strings(plan))
        assert [k["name"] for k in plan["keys"] if not k["found"]] == ["OPENAI_API_KEY"], plan["keys"]
        assert plan["ready"] is False and plan["not_ready"]["reason"] == "not_measured", plan["not_ready"]
        assert world.start(plan["name"]).status >= 400
    assert left == []
    assert world.jobs() == [] and porcelain(world) == ""
