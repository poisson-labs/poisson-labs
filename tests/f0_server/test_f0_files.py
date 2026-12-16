"""F0.20 to F0.29 and F0.77: the files the server writes, and no others."""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import tomllib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from f0_support import (UTC, Lab, Shared, digests, local_server, moved, names_of, q, run_to_end, send, shared_support, stamp)

REGISTRATION_KEYS = ["schema", "here", "repos", "setup_sha256", "accepted_at", "written_by"]
SKIPPED_SCHEMA = "poisson.lab.skipped/1"
CONSENT_KEYS = {"schema", "install", "system_ids", "switch", "value", "at", "format", "by"}


def registration(lab: Lab) -> dict:
    return json.loads((lab.folder / ".poisson" / "lab" / "registration.json").read_text(encoding="utf-8"))


def pending(lab: Lab) -> list[dict]:
    return lab.api.items(f"/systems/{lab.s}/setup/changes")


def skipped_file(lab: Lab) -> Path:
    return lab.folder / ".poisson" / "lab" / "skipped.json"


# ---------------------------------------------------------------- F0.20, F0.21


def test_f0_20_holds_lt11(shared: Shared) -> None:
    """F0.20: the shared LT11, with the loader's own patterns."""
    shared.holds("LT11")


@pytest.mark.parametrize("scene", ["base", "setup_pending"])
def test_f0_20_no_file_outside_the_six_kinds(labs: Any, scene: str) -> None:
    """F0.20: after the scripted session of every open call, a session opened in a browser and
    a restart, every file under the server's root is one of the fixture's own, a `poisson.toml`
    or one of the six kinds: no session file, no cache, no database, no log of its own."""
    lab = labs(scene)
    lab.session()
    cookie = lab.cookie()
    lab.as_dashboard("GET", "/systems", cookie)
    run_to_end(lab.api, lab.fx)
    lab.backend.restart()
    patterns = [p for kind in lab.backend.written.values() for p in kind]
    stray = []
    for path in sorted(lab.root.rglob("*")):
        rel = path.relative_to(lab.root).as_posix()
        if not path.is_file() or "/.git/" in "/" + rel or (lab.fx.folder / rel).is_file():
            continue
        if rel in lab.backend.planted or rel.endswith("/poisson.toml"):
            continue
        if not any(fnmatch.fnmatch(rel, p) for p in patterns):
            stray.append(rel)
    assert stray == [], f"files outside the six kinds: {stray}"
    home = sorted(p.name for p in lab.home.iterdir())
    # `hosts` holds the `[[hosts]]` rows a person agreed may be sent a key, one file for each
    # system's folder: the home keeps it so that no checkout can bring its own.
    # `accepted` holds that a person accepted a system's setup file, kept the same way.
    assert set(home) <= {"service.token", "service.address", "install", "plans", "jobs", "systems", "hosts", "accepted",
                         "planted-key-file"}, home


def test_f0_20_a_jobs_folder_holds_only_its_named_files(lab: Lab) -> None:
    """F0.20: a job's folder holds `job.json`, `log.jsonl`, and for a compare job
    `diff.json` and `check.json`, and a baseline job's its `sweep.json`; a plan is one file.
    The runs layer adds the job's Prove spec, `spec/` with exactly `prove.toml` and `rollout.py`
    (F11.49), and keeps `sweep.json` for every job, a compare job's too. On this fixture nothing
    else the runs layer writes applies (no export left, no tape, no recording, no call through
    the gateway), so the folder still holds only these."""
    _, compare = run_to_end(lab.api, lab.fx)
    _, baseline = run_to_end(lab.api, lab.fx, "baseline")
    assert sorted(p.name for p in (lab.home / "jobs" / compare["name"]).iterdir()) == ["check.json", "diff.json", "job.json", "log.jsonl",
                                                                                       "spec", "sweep.json"]
    assert sorted(p.name for p in (lab.home / "jobs" / baseline["name"]).iterdir()) == ["job.json", "log.jsonl", "spec", "sweep.json"]
    for job in (compare, baseline):
        assert sorted(p.name for p in (lab.home / "jobs" / job["name"] / "spec").iterdir()) == ["prove.toml", "rollout.py"], job["name"]
    assert all(p.is_file() and p.suffix == ".json" for p in (lab.home / "plans").iterdir())


def test_f0_21_holds_lt9_and_lt14(shared: Shared) -> None:
    """F0.21: the shared LT9 and LT14."""
    shared.holds("LT9", "LT14")


def test_f0_21_a_pointer_holds_schema_and_folder_and_nothing_else(lab: Lab) -> None:
    """F0.21: after the scripted session (which registers a second folder), every pointer file
    holds exactly `schema` and `folder`, the folder as an absolute path."""
    lab.session()
    pointers = sorted((lab.home / "systems").glob("*.json"))
    assert [p.stem for p in pointers] == sorted([lab.fx.system, lab.fx.manifest["second"]["name"]])
    for pointer in pointers:
        doc = json.loads(pointer.read_text(encoding="utf-8"))
        assert list(doc) == ["schema", "folder"], (pointer.name, list(doc))
        assert doc["schema"] == local_server.POINTER_SCHEMA
        assert os.path.isabs(doc["folder"]) and (Path(doc["folder"]) / "poisson.toml").is_file()
        assert b"poisson.lab.registration/1" not in pointer.read_bytes()


def test_f0_21_a_pointer_is_never_returned(lab: Lab) -> None:
    """F0.21: no answer of the scripted session holds the pointer's schema id."""
    session = lab.session()
    for call, reply in session.made:
        assert local_server.POINTER_SCHEMA.encode() not in reply.raw, call.id


# ---------------------------------------------------------------- F0.22 to F0.24


def test_f0_22_registration_after_o12_keeps_stage_1s_six_keys(lab: Lab) -> None:
    """F0.22: after O12 the registration has its six keys and no other, with only
    `accepted_at` and `setup_sha256` moved."""
    before = registration(lab)
    assert list(before) == REGISTRATION_KEYS
    text = lab.fx.setup_text + "\n# a comment added by the developer\n"
    lab.backend.advance(3600)
    lab.api.put(f"/systems/{lab.s}/setup", {"text": text, "by": "Sam Tester"}).must_be(200)
    after = registration(lab)
    assert sorted(after) == sorted(REGISTRATION_KEYS)
    assert {k: after[k] for k in ("schema", "here", "repos", "written_by")} == {k: before[k] for k in ("schema", "here", "repos", "written_by")}
    assert after["setup_sha256"] == hashlib.sha256(text.encode()).hexdigest() != before["setup_sha256"]
    assert after["accepted_at"] > before["accepted_at"]
    assert (lab.folder / "poisson.toml").read_text(encoding="utf-8") == text


def test_f0_22_registration_after_o14_keeps_stage_1s_six_keys(labs: Any) -> None:
    """F0.22: after O14 the same holds, and no `skipped` key or any other was added."""
    lab = labs("setup_pending")
    change = pending(lab)[0]
    before = registration(lab)
    lab.backend.advance(3600)
    lab.api.post(f"/systems/{lab.s}/setup/changes/{q(change['name'])}/accept").must_be(200)
    after = registration(lab)
    assert sorted(after) == sorted(REGISTRATION_KEYS)
    assert {k: after[k] for k in ("schema", "here", "repos", "written_by")} == {k: before[k] for k in ("schema", "here", "repos", "written_by")}
    assert after["setup_sha256"] == hashlib.sha256((lab.folder / "poisson.toml").read_bytes()).hexdigest()
    assert after["accepted_at"] > before["accepted_at"]


def test_f0_23_skip_adds_one_entry_and_changes_no_other_file(labs: Any) -> None:
    """F0.23: O15 adds one entry to `.poisson/lab/skipped.json` and changes no other file; the
    change is gone from O13's pending list, and stays gone after `restart()`."""
    lab = labs("setup_pending")
    first = pending(lab)
    assert len(first) == 2
    change = first[-1]
    before = digests(lab.root)
    reply = lab.api.post(f"/systems/{lab.s}/setup/changes/{q(change['name'])}/skip", {"by": "Sam Tester"}).must_be(200)
    assert reply.json["status"] == "skipped"
    assert moved(before, digests(lab.root)) == ["repo/.poisson/lab/skipped.json"]
    doc = json.loads(skipped_file(lab).read_text(encoding="utf-8"))
    assert list(doc) == ["schema", "skipped"] and doc["schema"] == SKIPPED_SCHEMA
    assert len(doc["skipped"]) == 1
    entry = doc["skipped"][0]
    assert set(entry) == {"change", "hunk_sha256", "skipped_at", "by"}
    assert entry["change"] == change["id"] and UTC.match(entry["skipped_at"])
    assert len(entry["hunk_sha256"]) == 64 and int(entry["hunk_sha256"], 16) >= 0
    assert [c["name"] for c in pending(lab)] == [first[0]["name"]]
    lab.backend.restart()
    assert [c["name"] for c in pending(lab)] == [first[0]["name"]]
    assert registration(lab).keys() == set(REGISTRATION_KEYS)


def test_f0_23_the_setup_file_and_the_registration_are_untouched_by_a_skip(labs: Any) -> None:
    """F0.23: O15 touches neither `poisson.toml` nor `registration.json`."""
    lab = labs("setup_pending")
    change = pending(lab)[0]
    setup, record = (lab.folder / "poisson.toml").read_bytes(), (lab.folder / ".poisson/lab/registration.json").read_bytes()
    lab.api.post(f"/systems/{lab.s}/setup/changes/{q(change['name'])}/skip").must_be(200)
    assert (lab.folder / "poisson.toml").read_bytes() == setup
    assert (lab.folder / ".poisson/lab/registration.json").read_bytes() == record


def test_f0_24_a_skipped_change_whose_hunk_differs_is_pending_again(labs: Any) -> None:
    """F0.24: when the hunk proposed for a skipped change then differs, the change is pending
    again and its entry is gone from `skipped.json`; the change skipped beside it stays skipped."""
    lab = labs("setup_pending")
    first = pending(lab)
    for change in first:
        lab.api.post(f"/systems/{lab.s}/setup/changes/{q(change['name'])}/skip").must_be(200)
    assert pending(lab) == []
    assert len(json.loads(skipped_file(lab).read_text())["skipped"]) == 2
    drift = lab.backend.drift
    target = next(c for c in drift.changes if not c["citation_only"])
    index = drift.changes.index(target)
    drift.changes[index] = {**target, "hunk": {"old": target["hunk"]["old"], "new": target["hunk"]["new"] + "# proposed another way\n"}}
    again = pending(lab)
    assert len(again) == 1
    assert again[0]["id"] in {c["id"] for c in first}, "the change came back under another id"
    assert "# proposed another way" in json.dumps(again[0]["hunk"])
    left = json.loads(skipped_file(lab).read_text())["skipped"]
    assert len(left) == 1 and left[0]["change"] != again[0]["id"]


# ---------------------------------------------------------------- F0.25


def replay_gets(lab: Lab, session: Any, skip: tuple[str, ...] = ()) -> int:
    asked = 0
    for call, reply in session.made:
        if reply.method != "GET" or call.id in skip:
            continue
        headers = {"Authorization": f"Bearer {lab.backend.token}", "X-Poisson-Client": "cli", "X-Poisson-Contract": "1.1",
                   "X-Poisson-Install": lab.api.install, "X-Poisson-Content": "yes"}
        assert send("GET", reply.url, headers, None).status == reply.status, reply.url
        asked += 1
    return asked


def test_f0_25_no_get_writes_any_file(lab: Lab) -> None:
    """F0.25: with every record made, one `GET` of every open call that has one, and of every
    dashboard page, writes or rewrites no file under the server's root or in the tools' store."""
    session = lab.session()
    run_to_end(lab.api, lab.fx)
    cookie = lab.cookie()
    before, store = stamp(lab.root), stamp(lab.tools.store)
    assert replay_gets(lab, session) >= 25
    for run in (lab.captured, lab.fx.baseline["name"]):
        lab.api.get(f"/runs/{q(run)}/where").must_be(200)
        for row in lab.rows(run)[:2]:
            lab.one_row(run, row["id"])
    for name in names_of(lab.api, f"/systems/{lab.s}/comparisons"):
        for tail in ("", "/diff", "/check", "/where", "/rows"):
            lab.api.get(f"/comparisons/{q(name)}{tail}")
    for page in lab.backend.pages:
        assert lab.open_page(page, cookie=cookie).status == 200
        lab.open_page(page)
    assert moved(before, stamp(lab.root)) == []
    assert moved(store, stamp(lab.tools.store)) == []


def test_f0_25_with_a_drift_check_only_o13_writes(labs: Any) -> None:
    """F0.25: with a drift check giving changes, no `GET` but O13 writes;
    O13 applies the citation-only change to `poisson.toml` and moves the registration's digest."""
    lab = labs("setup_pending")
    before = stamp(lab.root)
    for path in ("/systems", f"/systems/{lab.s}", f"/systems/{lab.s}/setup", f"/systems/{lab.s}/send", f"/systems/{lab.s}/map",
                 f"/comparisons/{q(lab.swap['name'])}", f"/systems/{lab.s}/baseline"):
        lab.api.get(path).must_be(200)
    assert moved(before, stamp(lab.root)) == [], "a GET other than O13 wrote a file"
    lab.api.get(f"/systems/{lab.s}/setup/changes").must_be(200)
    wrote = moved(before, stamp(lab.root))
    # The digest of the accepted file moves in both places that hold it: the checkout's record,
    # and the home's, which is the one a plan reads.
    in_home = {name for name in wrote if fnmatch.fnmatch(name, "home/accepted/*.json")}
    assert "repo/poisson.toml" in wrote and set(wrote) - in_home <= {"repo/poisson.toml", "repo/.poisson/lab/registration.json"}, wrote
    assert len(in_home) == 1, wrote
    assert registration(lab)["setup_sha256"] == hashlib.sha256((lab.folder / "poisson.toml").read_bytes()).hexdigest()
    assert registration(lab)["accepted_at"] == lab.fx.accepted_at, "a citation-only change moved the accept time"
    after = stamp(lab.root)
    lab.api.get(f"/systems/{lab.s}/setup/changes").must_be(200)
    assert moved(after, stamp(lab.root)) == [], "O13 wrote again with nothing new to apply"


# ---------------------------------------------------------------- F0.26


class Renames:
    """Every rename the process makes, seen before it happens; one path can be made to fail."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch):
        self.seen: list[tuple[str, str]] = []
        self.fail_on: str | None = None
        for name in ("replace", "rename"):
            real = getattr(os, name)

            def patched(src: Any, dst: Any, *a: Any, _real: Any = real, **k: Any) -> Any:
                self.seen.append((os.fsdecode(src), os.fsdecode(dst)))
                if self.fail_on and os.fsdecode(dst).endswith(self.fail_on):
                    raise OSError(5, "the write was interrupted before its rename (planted by the test)")
                return _real(src, dst, *a, **k)

            monkeypatch.setattr(os, name, patched)


WRITES = {
    "poisson.toml by O12": ("poisson.toml", lambda lab: lab.api.put(f"/systems/{lab.s}/setup", {"text": lab.fx.setup_text + "\n# changed\n"})),
    "registration.json by O12": ("registration.json", lambda lab: lab.api.put(f"/systems/{lab.s}/setup", {"text": lab.fx.setup_text + "\n# changed\n"})),
    "poisson.toml by O17": ("poisson.toml", lambda lab: lab.api.put(f"/systems/{lab.s}/send", {"send": True, "tool_names": "clear", "key_env": None, "by": "Sam Tester"})),
}


@pytest.mark.parametrize("which", sorted(WRITES))
def test_f0_26_an_interrupted_write_leaves_the_old_file_whole(lab: Lab, monkeypatch: pytest.MonkeyPatch, which: str) -> None:
    """F0.26: a write that fails before its rename leaves the old file byte for byte, the call
    answers an error, and the same call afterwards writes the file whole."""
    name, call = WRITES[which]
    file = next(p for p in (lab.folder / "poisson.toml", lab.folder / ".poisson/lab/registration.json") if p.name == name)
    old = file.read_bytes()
    renames = Renames(monkeypatch)
    renames.fail_on = name
    reply = call(lab)
    assert reply.status >= 500, f"an interrupted write answered {reply.status}"
    assert file.read_bytes() == old, "the old file was not left whole"
    renames.fail_on = None
    call(lab).must_be(200)
    assert file.read_bytes() != old


def test_f0_26_every_file_is_written_through_one_rename_in_its_own_folder(lab: Lab, monkeypatch: pytest.MonkeyPatch) -> None:
    """F0.26: each file the server writes arrives by a rename from a temporary file in
    the same folder, and no temporary file is left behind."""
    renames = Renames(monkeypatch)
    lab.api.put(f"/systems/{lab.s}/setup", {"text": lab.fx.setup_text + "\n# changed\n"}).must_be(200)
    lab.api.put(f"/systems/{lab.s}/send", {"send": True, "tool_names": "clear", "key_env": None, "by": "Sam Tester"}).must_be(200)
    p, job = run_to_end(lab.api, lab.fx)
    wanted = {str(lab.folder / "poisson.toml"), str(lab.folder / ".poisson/lab/registration.json"),
              str(lab.folder / ".poisson/lab/consent.jsonl"), str(lab.home / "plans" / f"{p['name']}.json"),
              str(lab.home / "jobs" / job["name"] / "job.json"), str(lab.home / "jobs" / job["name"] / "diff.json"),
              str(lab.home / "jobs" / job["name"] / "check.json")}
    arrived = {os.path.realpath(dst): os.path.realpath(src) for src, dst in renames.seen}
    for file in sorted(wanted):
        real = os.path.realpath(file)
        assert real in arrived, f"{file} was not written through a rename"
        assert os.path.dirname(arrived[real]) == os.path.dirname(real), f"{file} came from another folder"
    written = {os.path.realpath(dst) for _, dst in renames.seen}
    for src, _ in renames.seen:
        assert not os.path.exists(src) or os.path.realpath(src) in written, f"a temporary file was left: {src}"


# ---------------------------------------------------------------- F0.27, F0.28


def test_f0_27_lists_answer_the_same_after_a_restart(lab: Lab) -> None:
    """F0.27: after `restart()`, with everything held in memory lost, O6, O21, O25, O29 and
    O32 answer as before, and so do a plan, a job, a run and a comparison fetched alone."""
    p, job = run_to_end(lab.api, lab.fx)
    shared_support.plan(lab.api, lab.fx, "baseline")
    paths = ["/systems", f"/systems/{lab.s}/plans", "/jobs", f"/systems/{lab.s}/runs", f"/systems/{lab.s}/comparisons"]
    alone = [f"/plans/{q(p['name'])}", f"/jobs/{q(job['name'])}", f"/runs/{q(lab.captured)}", f"/comparisons/{q(job['result']['name'])}",
             f"/systems/{lab.s}", f"/systems/{lab.s}/baseline"]
    before = {path: lab.api.items(path, limit=200) for path in paths}
    before.update({path: lab.api.get(path).must_be(200).json for path in alone})
    lab.backend.restart()
    for path in paths:
        assert lab.api.items(path, limit=200) == before[path], path
    for path in alone:
        assert lab.api.get(path).must_be(200).json == before[path], path


@pytest.mark.parametrize("what", ["gone", "no_setup"])
def test_f0_28_a_pointer_whose_folder_is_gone_is_listed_not_dropped(lab: Lab, what: str) -> None:
    """F0.28: a pointer whose folder is gone, or holds no setup file, gives a listed system
    with `state: null` and `problem: "folder_missing"`, and every other system still answers."""
    folder = lab.root / "ghost"
    if what == "no_setup":
        folder.mkdir()
    (lab.home / "systems" / "cs-ghost.json").write_text(json.dumps({"schema": local_server.POINTER_SCHEMA, "folder": str(folder)}), encoding="utf-8")
    lab.backend.restart()
    systems = {s["name"]: s for s in lab.api.items("/systems")}
    assert set(systems) == {lab.fx.system, "cs-ghost"}
    assert systems["cs-ghost"]["state"] is None and systems["cs-ghost"]["problem"] == "folder_missing"
    one = lab.api.get("/systems/cs-ghost").must_be(200).json
    assert one["state"] is None and one["problem"] == "folder_missing"
    good = lab.api.get(f"/systems/{lab.s}").must_be(200).json
    assert good["state"] in ("set_up", "baseline", "measured") and good["problem"] is None
    assert lab.api.items(f"/systems/{lab.s}/runs") and lab.api.get(f"/systems/{lab.s}/setup").status == 200
    assert (lab.home / "systems" / "cs-ghost.json").is_file(), "the pointer was dropped"


# ---------------------------------------------------------------- F0.29, F0.77


def put_send(lab: Lab, system: str | None = None, **body: Any) -> Any:
    full = {"send": True, "tool_names": "clear", "key_env": None, "by": "Sam Tester", **body}
    return lab.api.put(f"/systems/{q(system or lab.fx.system)}/send", full)


def consent(lab: Lab, folder: Path | None = None) -> list[dict]:
    file = (folder or lab.folder) / ".poisson" / "lab" / "consent.jsonl"
    return [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines()] if file.is_file() else []


def test_f0_29_holds_ot86(shared: Shared) -> None:
    """F0.29: the consent record reaches the result record: the shared OT86."""
    shared.holds("OT86")


def test_f0_29_o17_changes_only_the_cloud_keys(lab: Lab) -> None:
    """F0.29: O17 changes the three `[cloud]` keys in `poisson.toml` and leaves every other
    byte of the file as it was."""
    file = lab.folder / "poisson.toml"
    before = file.read_text(encoding="utf-8")
    head, table = before.split("[cloud]")
    put_send(lab, send=True, tool_names="keyed", key_env="CS_AGENTS_NAMES_KEY").must_be(200)
    after = file.read_text(encoding="utf-8")
    assert after.startswith(head + "[cloud]"), "bytes outside [cloud] changed"
    assert tomllib.loads(after)["cloud"] == {"send": True, "tool_names": "keyed", "key_env": "CS_AGENTS_NAMES_KEY"}
    assert {k: v for k, v in tomllib.loads(after).items() if k != "cloud"} == {k: v for k, v in tomllib.loads(before).items() if k != "cloud"}
    put_send(lab, send=False, tool_names="clear", key_env=None).must_be(200)
    back = tomllib.loads(file.read_text(encoding="utf-8"))["cloud"]
    assert back["send"] is False and back["tool_names"] == "clear" and back.get("key_env") is None
    assert file.read_text(encoding="utf-8").startswith(head + "[cloud]")
    assert table.strip().splitlines()[0] in file.read_text(encoding="utf-8")


def test_f0_29_a_change_of_send_appends_one_consent_line(lab: Lab) -> None:
    """F0.29: a change of `send` appends one `poisson.consent/1` line to `consent.jsonl`; a
    call that leaves `send` as it was appends none."""
    assert consent(lab) == []
    put_send(lab, send=True).must_be(200)
    lines = consent(lab)
    assert len(lines) == 1
    line = lines[0]
    assert set(line) == CONSENT_KEYS and line["schema"] == "poisson.consent/1"
    assert (line["switch"], line["value"], line["by"], line["format"]) == ("send", True, "Sam Tester", "poisson.api.result/1")
    assert line["install"] == lab.fx.install and UTC.match(line["at"])
    put_send(lab, send=True, tool_names="keyed", key_env="CS_AGENTS_NAMES_KEY").must_be(200)
    put_send(lab, send=True).must_be(200)
    assert consent(lab) == lines, "a call that left `send` as it was appended a consent line"
    put_send(lab, send=False, by="Alex Other").must_be(200)
    both = consent(lab)
    assert len(both) == 2 and both[0] == line
    assert (both[1]["value"], both[1]["by"]) == (False, "Alex Other")


def test_f0_77_the_ignore_file_is_written_before_the_labs_own_files(lab: Lab) -> None:
    """F0.77: in a folder whose `.poisson/lab/` did not exist, the server writes `.gitignore`
    holding `*` before `consent.jsonl`."""
    second = lab.root / "second"
    name = lab.api.post("/systems", {"dir": str(second)}).must_be(201).json["name"]
    put_send(lab, name, send=True).must_be(200)
    own = second / ".poisson" / "lab"
    assert (own / ".gitignore").read_text(encoding="utf-8").strip() == "*"
    assert len(consent(lab, second)) == 1
    assert (own / ".gitignore").stat().st_mtime_ns <= (own / "consent.jsonl").stat().st_mtime_ns


def test_f0_77_f7s_writer_still_works_beside_the_two_files(labs: Any) -> None:
    """F0.77: with `skipped.json` and `consent.jsonl` both present, F7's `write_registration`
    still succeeds."""
    from poisson_labs import downstream

    lab = labs("setup_pending")
    lab.api.post(f"/systems/{lab.s}/setup/changes/{q(pending(lab)[0]['name'])}/skip").must_be(200)
    put_send(lab, send=True).must_be(200)
    own = lab.folder / ".poisson" / "lab"
    assert (own / "skipped.json").is_file() and (own / "consent.jsonl").is_file()
    assert (own / ".gitignore").read_text(encoding="utf-8").strip() == "*"
    done = downstream.write_registration(lab.folder / "poisson.toml", here="cs-agents", repos={}, accept=True,
                                         now=datetime(2026, 11, 17, 9, 0, tzinfo=timezone.utc))
    assert isinstance(done, downstream.Registration), done
    assert (own / "skipped.json").is_file() and (own / "consent.jsonl").is_file()


@pytest.mark.parametrize("call", ["O15", "O17"])
def test_f0_77_a_lab_folder_that_is_not_the_labs_own_is_refused(labs: Any, call: str) -> None:
    """F0.77: in a `.poisson/lab/` that holds a file and no `*` ignore file, O15 and O17
    answer `refused`, `lab_folder_not_own`, and write nothing."""
    lab = labs("setup_pending")
    changes_ = pending(lab)
    (lab.folder / ".poisson" / "lab" / ".gitignore").unlink()
    before = digests(lab.root)
    if call == "O15":
        reply = lab.api.post(f"/systems/{lab.s}/setup/changes/{q(changes_[0]['name'])}/skip")
    else:
        reply = put_send(lab, send=True)
    reply.must_be_error(409, "refused", "lab_folder_not_own")
    assert moved(before, digests(lab.root)) == []
