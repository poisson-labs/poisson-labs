"""Laying the demo down (KD.10 to KD.12). Lanes G and N.

The demo is laid down by the server's own O8 with `{demo: true}`. The copy goes in the folder the
command runs in: the tests send it as `dir`, the one other field O8 already takes (README.md,
"What the lab must offer").
"""

from __future__ import annotations

import json
import re
from typing import Any

import pytest

import kd_support as s
import kd_world as kw

SECOND = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


def commit_text(world: Any) -> str:
    return world.git("cat-file", "commit", "HEAD")


# ---------------------------------------------------------------- KD.10

@pytest.mark.git
def test_kd_10_o8_copies_the_repo_and_makes_one_commit(world: Any, fixture_demo: Any) -> None:
    """KD.10: `repo/` is copied whole into a new folder named for the system, and the folder is
    a git checkout with one commit that holds exactly those files, its working tree clean."""
    s.lab(s.DEMO)
    record = world.lay()
    manifest = fixture_demo.manifest
    assert record["name"] == manifest["system"] and world.folder == world.work / manifest["system"]
    assert s.tree(world.folder, skip=(".git", ".poisson")) == s.tree(fixture_demo.root / "repo")
    assert world.git("rev-list", "--count", "HEAD").strip() == "1"
    tracked = sorted(world.git("ls-files").split())
    assert tracked == sorted(s.tree(fixture_demo.root / "repo")), "the one commit holds the repo's files and no other"
    assert world.status() == "", world.status()
    assert world.git("stash", "list") == "" and world.git("tag") == ""


@pytest.mark.git
def test_kd_10_the_commit_reads_none_of_the_persons_git_settings(worlds: Any) -> None:
    """KD.10: with a person's name, email, signing key, signing switched
    on, a hooks path, a template with hooks and fsmonitor all set globally, the one commit has
    the lab's fixed author, no signature, and no hook, template or signing program ran."""
    s.lab(s.DEMO)
    authors = []
    for _ in range(2):
        world = worlds()
        marker = world.plant_git_settings()
        world.lay()
        text = commit_text(world)
        assert kw.PLANTED_NAME not in text and kw.PLANTED_EMAIL not in text, text
        assert "gpgsig" not in text and "-----BEGIN" not in text, "the commit is signed"
        assert marker.read_text(encoding="utf-8") == "", f"a hook, a template's hook or the signing program ran: {marker.read_text()}"
        assert world.git("rev-parse", "--abbrev-ref", "HEAD").strip() != "planted-branch"
        inside = [p for p in (world.folder / ".git").rglob("*") if p.is_file()]
        assert not [p for p in inside if kw.PLANTED_TEMPLATE.encode() in p.read_bytes()[:4096]], "the person's template was copied in"
        assert not [p for p in inside if p.parent.name == "hooks" and not p.name.endswith(".sample")], "a hook was laid in the checkout"
        local = world.git("config", "--local", "--list")
        assert kw.PLANTED_NAME not in local and kw.PLANTED_SIGNING_KEY not in local and "-person/hooks" not in local, local
        authors.append([line for line in text.splitlines() if line.startswith(("author ", "committer "))])
        assert world.status() == ""
    # the author is fixed: the same name and email on every machine, for author and committer
    who = [[re.sub(r" \d+ [+-]\d{4}$", "", line.split(" ", 1)[1]) for line in pair] for pair in authors]
    assert who[0] == who[1] and who[0][0] == who[0][1], who


@pytest.mark.git
def test_kd_10_it_writes_the_registration_and_the_demo_record(world: Any, fixture_demo: Any) -> None:
    """KD.10: `.poisson/lab/` holds the registration, accepted (the demo's file ships accepted),
    with the setup file's digest, and `demo.json`, `poisson.lab.demo/1`:
    `{schema, demo, version, change_applied_at: null}`."""
    s.lab(s.DEMO)
    world.lay()
    registration = s.read_json(world.folder / ".poisson" / "lab" / "registration.json")
    assert SECOND.match(str(registration["accepted_at"])), registration
    assert registration["setup_sha256"] == s.sha256(world.folder / "poisson.toml")
    record = world.record()
    assert record == {"schema": s.RECORD_SCHEMA, "demo": fixture_demo.manifest["system"], "version": fixture_demo.version,
                      "change_applied_at": None}, record
    assert list(record) == ["schema", "demo", "version", "change_applied_at"]
    setup = world.api.get(f"/systems/{world.sys}/setup").must_be(200).json
    assert setup["accepted_at"] == registration["accepted_at"] and setup["problems"] == []
    assert s.sha256(world.folder / "poisson.toml") == s.sha256(fixture_demo.root / "repo" / "poisson.toml"), "the setup file is the wheel's, untouched"


@pytest.mark.git
def test_kd_10_it_registers_the_system_and_says_where_the_copy_is(world: Any, fixture_demo: Any) -> None:
    """KD.10: the folder is registered as a system (O6 lists it, O7 answers it, a baseline can
    be planned on it at once), and what O8 answers names the system the folder is named for."""
    s.lab(s.DEMO)
    record = world.lay()
    assert record["schema"] == "poisson.api.system/1" and record["problem"] is None and record["state"] == "set_up"
    assert record["name"] in [one["name"] for one in world.api.items("/systems")]
    assert world.system()["id"] == record["id"]
    plan = world.planned("baseline")
    assert plan["ready"] is True, plan["not_ready"]
    assert plan["episodes"] == len(fixture_demo.manifest["scenarios"]) * fixture_demo.manifest["replicates"]


@pytest.mark.git
def test_kd_10_a_folder_that_is_already_this_demo_is_used_as_it_is(world: Any) -> None:
    """KD.10: asked again in the same folder, O8 answers the same system and writes nothing."""
    s.lab(s.DEMO)
    first = world.lay()
    before = s.snapshot(world.folder)
    again = world.lay_reply()
    assert again.status in (200, 201) and again.json["id"] == first["id"], (again.status, again.json)
    assert s.moved(before, s.snapshot(world.folder)) == []
    assert [one["name"] for one in world.api.items("/systems")].count(first["name"]) == 1


@pytest.mark.git
def test_kd_10_the_tapes_are_not_copied(world: Any, fixture_demo: Any) -> None:
    """KD.10: the tapes stay in the installed wheel; none is under the demo's folder or the
    lab's home after it is laid down, and the wheel's own files are as they were."""
    s.lab(s.DEMO)
    before = s.tree(fixture_demo.site)
    world.lay()
    for root in (world.folder, world.home):
        assert not list(root.rglob("*.jsonl.gz")), f"a tape was copied under {root}"
        assert not [p for p in root.rglob("manifest.json") if "tapes" in p.parts]
    assert s.tree(fixture_demo.site) == before


# ---------------------------------------------------------------- KD.11

@pytest.mark.git
def test_kd_11_it_writes_inside_the_new_folder_and_the_labs_home_only(world: Any, fixture_demo: Any) -> None:
    """KD.11: beside the new folder, nothing of the folder the command runs in changes; nothing
    is written beside that folder, in the person's home folder or in the wheel."""
    s.lab(s.DEMO)
    (world.work / "notes.txt").write_text("a file of the person's own\n", encoding="utf-8")
    (world.work / "other").mkdir()
    (world.work / "other" / "kept.md").write_text("kept\n", encoding="utf-8")
    around = world.tmp.parent
    skip = (world.tmp.name, world.tmp.name + "-tools")         # the server's own home and the stand-in tools
    before, wheel = s.snapshot_under(around, skip=skip), s.tree(fixture_demo.site)
    record = world.lay()
    after = s.snapshot_under(around, skip=skip)
    made = world.work.name + "/" + record["name"]
    changed = [k for k in s.moved(before, after) if k != made and not k.startswith(made + "/")]
    assert changed in ([], [world.work.name]), f"written outside the new folder and the lab's home: {changed[:20]}"
    assert sorted(p.name for p in world.work.iterdir()) == sorted(["notes.txt", "other", record["name"]])
    assert s.tree(fixture_demo.site) == wheel
    pointers = [p for p in world.home.rglob("*") if p.is_file() and record["name"] in p.name]
    assert pointers, "the lab's home holds no record of the new system"


@pytest.mark.git
@pytest.mark.parametrize("what", ["a folder of the person's own", "a checkout of another repo", "a file", "another demo's folder",
                                  "this demo at another version"])
def test_kd_11_a_folder_that_is_not_this_demo_is_left_untouched(world: Any, fixture_demo: Any, what: str) -> None:
    """KD.11: when the folder the demo would take exists and is anything else,
    nothing is written, no system is registered, and the refusal says so and names
    `poisson --dir`."""
    s.lab(s.DEMO)
    name = fixture_demo.manifest["system"]
    there = world.work / name
    if what == "a file":
        there.write_text("not a folder\n", encoding="utf-8")
    else:
        there.mkdir()
        (there / "mine.py").write_text("print('the person\\'s own')\n", encoding="utf-8")
    if what == "a checkout of another repo":
        s.git(there, "init", "-q", "-b", "main")
        s.git(there, "add", "-A")
        s.git(there, "commit", "-q", "-m", "the person's own")
    if what in ("another demo's folder", "this demo at another version"):
        (there / ".poisson" / "lab").mkdir(parents=True)
        other = {"schema": s.RECORD_SCHEMA, "demo": "some-other-demo" if what == "another demo's folder" else name,
                 "version": fixture_demo.version if what == "another demo's folder" else "0.0.0.dev9", "change_applied_at": None}
        (there / ".poisson" / "lab" / "demo.json").write_text(json.dumps(other), encoding="utf-8")
    before, home = s.snapshot(world.work), s.tree(world.home, skip=("service.token",))
    listed = [one["name"] for one in world.api.items("/systems")]
    reply = world.lay_reply()
    assert 400 <= reply.status < 500 or reply.status == 503, (reply.status, reply.json)
    assert reply.json["schema"] == "poisson.api.error/1"
    assert "poisson --dir" in reply.json["sentence"], reply.json["sentence"]
    assert s.moved(before, s.snapshot(world.work)) == []
    assert [one["name"] for one in world.api.items("/systems")] == listed
    assert not [k for k in s.moved(home, s.tree(world.home, skip=("service.token",))) if name in k], "a pointer to the folder was written"


@pytest.mark.chat
def test_kd_11_the_chat_lays_the_demo_down_and_says_where(world: Any, fixture_demo: Any) -> None:
    """KD.11: "1 Use the demo repo", chosen in the chat, the demo is laid down inside
    the folder the chat runs in, and the chat says the path in one line."""
    s.lab(s.DEMO)
    name = fixture_demo.manifest["system"]
    term = world.terminal(cwd=world.work, first_run=True)
    try:
        assert s.to_the_repo_choice(term), term.text[-1500:]
        at = term.type("1")
        assert term.until(str(world.work / name), 60, after=at) or term.until(name, 5, after=at), term.text[-1500:]
        term.type("/exit")
    finally:
        term.end(30)
    said = term.text[at:]
    assert str(world.work / name) in said.replace("\n", ""), said
    assert len([line for line in said.splitlines() if name in line and "/" in line]) == 1, "the path is said in one line"
    assert (world.work / name / "poisson.toml").is_file() and (world.work / name / ".poisson" / "lab" / "demo.json").is_file()
    assert name in [one["name"] for one in world.api.items("/systems")]
    assert sorted(p.name for p in world.work.iterdir()) == [name]


@pytest.mark.chat
def test_kd_11_the_chat_says_a_taken_folder_is_not_this_demo_and_names_poisson_dir(world: Any, fixture_demo: Any) -> None:
    """KD.11: when the folder the demo would take is there and is anything else, the
    chat says so, names `poisson --dir`, and nothing is written."""
    s.lab(s.DEMO)
    name = fixture_demo.manifest["system"]
    (world.work / name).mkdir()
    (world.work / name / "mine.py").write_text("print('the person\\'s own')\n", encoding="utf-8")
    before = s.snapshot(world.work)
    listed = [one["name"] for one in world.api.items("/systems")]
    term = world.terminal(cwd=world.work, first_run=True)
    try:
        assert s.to_the_repo_choice(term), term.text[-1500:]
        at = term.type("1")
        assert term.until("poisson --dir", 60, after=at), term.text[-1500:]
        term.type("/exit")
    finally:
        term.end(30)
    assert s.moved(before, s.snapshot(world.work)) == []
    assert [one["name"] for one in world.api.items("/systems")] == listed


# ---------------------------------------------------------------- KD.12

@pytest.mark.network
def test_kd_12_laying_down_opens_no_connection(world: Any) -> None:
    """KD.12: with the network made to raise, laying down succeeds; the
    server tried nothing beyond this machine, and git was asked for nothing that fetches."""
    s.lab(s.DEMO)
    log = world.watch_git()
    with s.network_raises() as left:
        record = world.lay()
        assert world.system()["problem"] is None
    assert left == [], left
    assert [h for h in world.backend.outbound() if not kw.loopback(h)] == [], world.backend.outbound()
    verbs = world.git_verbs(log)
    assert "commit" in verbs and not [v for v in verbs if v in kw.GIT_FETCHES], verbs
    assert not (world.folder / ".git" / "config").read_text(encoding="utf-8").count("[remote "), "the checkout names a remote"
    assert record["name"]


@pytest.mark.network
def test_kd_12_no_later_command_fetches_the_demo(world: Any) -> None:
    """KD.12, "at first run or after it": a plan, a start and a finished run on the demo, the
    network still made to raise, open no connection and ask git for nothing that fetches."""
    s.lab(s.DEMO)
    log = world.watch_git()
    with s.network_raises() as left:
        world.lay()
        _, job = world.done("smoke")
    assert left == [], left
    assert [h for h in world.backend.outbound() if not kw.loopback(h)] == []
    assert not [v for v in world.git_verbs(log) if v in kw.GIT_FETCHES]
    assert job["status"] == "done"


@pytest.mark.network
def test_kd_12_without_the_wheel_nothing_is_fetched(worlds: Any) -> None:
    """KD.12: on a machine where the demo wheel is not installed, O8 with `{demo: true}` answers
    that the demo is not there. It fetches nothing in its place and writes nothing."""
    s.lab(s.DEMO)
    world = worlds(demo=None)
    log = world.watch_git()
    before = s.snapshot(world.work)
    with s.network_raises() as left:
        reply = world.lay_reply()
    assert reply.status == 503 and reply.json["error"] == "unavailable" and reply.json["reason"] == "demo_missing", (reply.status, reply.json)
    assert left == [] and [h for h in world.backend.outbound() if not kw.loopback(h)] == []
    assert not [v for v in world.git_verbs(log) if v in kw.GIT_FETCHES]
    assert s.moved(before, s.snapshot(world.work)) == []


@pytest.mark.git
def test_kd_12_laying_down_needs_git_and_says_so(world: Any) -> None:
    """KD.12: without git the demo is not laid down, the answer says git is needed, and
    nothing is offered or written in its place."""
    s.lab(s.DEMO)
    world.hide_git()
    before = s.snapshot(world.work)
    reply = world.lay_reply()
    assert reply.status >= 400 and "git" in reply.json["sentence"], (reply.status, reply.json)
    assert s.moved(before, s.snapshot(world.work)) == []
    assert world.demo.manifest["system"] not in [one["name"] for one in world.api.items("/systems")]
