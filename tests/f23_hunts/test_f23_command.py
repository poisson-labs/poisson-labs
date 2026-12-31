"""`poisson results write --hunt NAME --to FOLDER`: the record of each run of one hunt, each a file.

It writes what is there and says how many rows each run holds. It does not judge whether a hunt is
whole. It refuses what is broken, and then it writes nothing at all.
"""

from __future__ import annotations

import hashlib
import http.client
import http.server
import json
import os
import re
import shutil
import signal
import sys
import threading
import time
from pathlib import Path
from typing import Any

import pytest

import f23_desk as desk
import f23_journey
import f23_made as made
import f23_rules as rules
from f23_world import kill_at, lay_ordinary_run, read

#: One run's line: the file, the stage, and how many rows the run holds.
LINE = re.compile(r"  (?P<file>[a-z0-9-]+-hunt-[0-9a-f]{12}\.json)   (?P<stage>[a-z]+), (?P<rows>\d+) runs?")
FIRST = re.compile(r"wrote (?P<count>\d+) records? to (?P<to>.+)")
KEPT = Path(__file__).resolve().parent / "kept"
USAGE = "poisson results preview NAME | poisson results format | poisson results write --hunt NAME --to FOLDER"


def lines_of(done: Any) -> tuple[re.Match[str], dict[str, tuple[str, int]], str]:
    """What the command printed: its first line, each run's line by its file, and its last line."""
    lines = done.stdout.splitlines()
    assert done.returncode == 0 and lines, f"the command wrote nothing: exit {done.returncode}, {done.stderr}"
    first = FIRST.fullmatch(lines[0])
    assert first is not None, done.stdout
    runs = {}
    for line in lines[1:-1]:
        found = LINE.fullmatch(line)
        assert found is not None, f"not a run's line: {line!r}"
        runs[found.group("file")] = (found.group("stage"), int(found.group("rows")))
    return first, runs, lines[-1]


def files_in(folder: Path) -> dict[str, bytes]:
    """Every file of a folder, hidden ones too, by name."""
    return {path.name: path.read_bytes() for path in folder.iterdir()}


def written_as_it_was(cut: Any) -> None:
    """One cut of the journey: the command wrote each run that was there, with the rows it then held."""
    done = cut.done
    assert done.returncode == 0 and done.stderr == "", done.stderr
    first, said, last = lines_of(done)
    assert (int(first.group("count")), first.group("to")) == (len(cut.runs), str(cut.folder))
    assert last == rules.CUT_SHORT_LINE
    assert said == {f"{run.name}.json": (run.stage, len(run.rows)) for run in cut.runs}
    # The control's line stands before the search's, where the hunt has both.
    stages = [stage for stage, _ in said.values()]
    assert "search" not in stages or stages.index("control") < stages.index("search")
    assert files_in(cut.folder) == {f"{name}.json": body for name, body in cut.bodies.items()}
    for run in cut.runs:
        record = read(cut.bodies[run.name])
        assert record["runs"][0] == rules.expected_run(run) and record["id"] == run.record_id


# ---- HR.24: what it writes


@pytest.mark.parametrize("label", ["rechecked", "rated"])
def test_hr_24_each_file_is_the_body_the_server_answers_and_nothing_is_beside_them(journey: Any, label: str) -> None:
    cut = journey.cuts[label]
    written_as_it_was(cut)
    for name, body in files_in(cut.folder).items():
        assert not name.startswith(".") and not body.endswith(b"\n") and body.startswith(b"{")
    # The server answers the same now.
    for run in journey.world.runs_of(cut.hunt):
        assert journey.world.preview(run.name).raw == cut.bodies[run.name]


def test_hr_24_the_whole_hunt_has_a_file_for_each_stage_but_the_rate(journey: Any) -> None:
    _, said, _ = lines_of(journey.cuts["rechecked"].done)
    assert {stage for stage, _ in said.values()} == set(rules.STAGES) - {"rate"}
    _, said, _ = lines_of(journey.cuts["rated"].done)
    assert list(said.values()) == [("rate", 50)]


def test_hr_24_the_folder_is_made_when_it_is_not_there(journey: Any, tmp_path: Path) -> None:
    to = tmp_path / "not" / "there" / "yet"
    done = journey.world.write("--hunt", journey.rate, "--to", str(to))
    assert done.returncode == 0 and len(files_in(to)) == 1


def test_hr_24_a_folder_named_from_where_the_command_runs_is_written_there(journey: Any) -> None:
    world = journey.world
    try:
        done = world.write("--hunt", journey.rate, "--to", "records-here")
        assert done.returncode == 0, done.stderr
        first, said, _ = lines_of(done)
        assert first.group("to") == "records-here" and set(files_in(world.folder / "records-here")) == set(said)
    finally:
        shutil.rmtree(world.folder / "records-here", ignore_errors=True)


# ---- HR.25: a second time


def test_hr_25_a_second_time_leaves_every_file_as_it_is(journey: Any, tmp_path: Path) -> None:
    world, to = journey.world, tmp_path / "records"
    assert world.write("--hunt", f23_journey.SHRUNK, "--to", str(to)).returncode == 0
    before = {path.name: (path.read_bytes(), path.stat().st_mtime_ns, path.stat().st_ino) for path in to.iterdir()}
    assert len(before) == 3
    time.sleep(0.05)
    done = world.write("--hunt", f23_journey.SHRUNK, "--to", str(to))
    assert done.returncode == 0 and done.stderr == ""
    assert "already there" in done.stdout
    assert {path.name: (path.read_bytes(), path.stat().st_mtime_ns, path.stat().st_ino) for path in to.iterdir()} == before


def test_hr_25_what_is_missing_is_written_beside_what_is_already_there(journey: Any, tmp_path: Path) -> None:
    world, to = journey.world, tmp_path / "records"
    assert world.write("--hunt", f23_journey.SHRUNK, "--to", str(to)).returncode == 0
    whole = files_in(to)
    gone = sorted(whole)[0]
    (to / gone).unlink()
    kept = {path.name: (path.stat().st_mtime_ns, path.stat().st_ino) for path in to.iterdir()}
    done = world.write("--hunt", f23_journey.SHRUNK, "--to", str(to))
    assert done.returncode == 0 and "already there" in done.stdout
    assert files_in(to) == whole
    assert {name: (path.stat().st_mtime_ns, path.stat().st_ino) for name, path in ((name, to / name) for name in kept)} == kept


# ---- HR.26: a file that holds something else


def test_hr_26_with_one_file_holding_other_bytes_nothing_is_written(journey: Any, tmp_path: Path) -> None:
    """Whichever of the hunt's files it is, and with none of the others there yet."""
    world = journey.world
    names = sorted(f"{run.name}.json" for run in world.runs_of(f23_journey.SHRUNK))
    assert len(names) == 3
    for index, name in enumerate(names):
        to = tmp_path / f"records-{index}"
        to.mkdir()
        (to / name).write_bytes(b'{"something": "else"}')
        done = world.write("--hunt", f23_journey.SHRUNK, "--to", str(to))
        assert (done.returncode, done.stdout) == (1, "")
        assert done.stderr == f"poisson results: {to}/{name} is there and holds something else. Nothing was written. Give another folder.\n"
        assert files_in(to) == {name: b'{"something": "else"}'}


def test_hr_26_with_one_file_changed_no_other_is_changed(journey: Any, tmp_path: Path) -> None:
    world, to = journey.world, tmp_path / "records"
    assert world.write("--hunt", f23_journey.SHRUNK, "--to", str(to)).returncode == 0
    last = sorted(files_in(to))[-1]
    (to / last).write_bytes((to / last).read_bytes() + b"\n")
    before = {path.name: (path.read_bytes(), path.stat().st_mtime_ns, path.stat().st_ino) for path in to.iterdir()}
    done = world.write("--hunt", f23_journey.SHRUNK, "--to", str(to))
    assert (done.returncode, done.stdout) == (1, "")
    assert done.stderr == f"poisson results: {to}/{last} is there and holds something else. Nothing was written. Give another folder.\n"
    assert {path.name: (path.read_bytes(), path.stat().st_mtime_ns, path.stat().st_ino) for path in to.iterdir()} == before


def test_hr_26_a_folder_that_is_a_file_or_cannot_be_written_is_said_and_nothing_is_written(journey: Any, tmp_path: Path) -> None:
    world = journey.world
    a_file = tmp_path / "a-file"
    a_file.write_text("held", encoding="utf-8")
    done = world.write("--hunt", journey.rate, "--to", str(a_file))
    assert (done.returncode, done.stdout) == (1, "") and done.stderr.startswith("poisson results: ") and done.stderr.count("\n") == 1
    assert a_file.read_text(encoding="utf-8") == "held"
    locked = tmp_path / "locked"
    locked.mkdir()
    locked.chmod(0o500)
    try:
        for to in (locked, locked / "inside"):
            done = world.write("--hunt", journey.rate, "--to", str(to))
            assert (done.returncode, done.stdout) == (1, "") and done.stderr.startswith("poisson results: ") and done.stderr.count("\n") == 1
            assert "Traceback" not in done.stderr
        assert list(locked.iterdir()) == []
    finally:
        locked.chmod(0o700)


# ---- HR.27: what it refuses


def refused_whole(world: Any, hunt: str, tmp_path: Path, sentence: str, runs: set[str]) -> str:
    """The command on a hunt it refuses: exit 1, one line, nothing written and no folder made. The run it named."""
    to = tmp_path / f"none-{time.monotonic_ns()}"
    done = world.write("--hunt", hunt, "--to", str(to))
    assert (done.returncode, done.stdout) == (1, ""), done.stderr
    found = re.fullmatch(r"poisson results: (?P<run>[^:\s]+): (?P<sentence>.+)\n", done.stderr)
    assert found is not None, done.stderr
    assert found.group("sentence") == sentence and found.group("run") in runs
    assert not to.exists()
    return found.group("run")


def test_hr_27_a_hunt_that_is_not_there_and_one_with_no_run(small: Any, tmp_path: Path) -> None:
    to = tmp_path / "none"
    done = small.write("--hunt", "no-such-hunt", "--to", str(to))
    assert (done.returncode, done.stdout, done.stderr) == (1, "", "poisson results: there is no hunt named no-such-hunt in break-runs.\n")
    empty = small.hunt_folder("holds-no-run")
    (empty / "store").mkdir(parents=True)
    shutil.copy(small.hunt_folder(desk.SMALL) / "hunt.json", empty / "hunt.json")
    try:
        done = small.write("--hunt", "holds-no-run", "--to", str(to))
        assert (done.returncode, done.stdout, done.stderr) == (1, "", "poisson results: the hunt holds-no-run holds no run yet.\n")
    finally:
        shutil.rmtree(empty)
    assert not to.exists()


def garbage(path: Path) -> None:
    path.write_bytes(b"\x00not what this file was\xff" * 7)


#: Each way a hunt is broken as a whole, by what is done to its folder.
WHOLE_HUNT = {
    "hunt.json-is-missing": lambda hunt: (hunt / "hunt.json").unlink(),
    "hunt.json-is-no-document": lambda hunt: garbage(hunt / "hunt.json"),
    "hunt.json-is-cut-off": lambda hunt: (hunt / "hunt.json").write_bytes((hunt / "hunt.json").read_bytes()[:200]),
    "hunt.json-is-a-list": lambda hunt: (hunt / "hunt.json").write_text("[]", encoding="utf-8"),
}


@pytest.mark.parametrize("how", list(WHOLE_HUNT))
def test_hr_27_a_hunt_whose_own_file_cannot_be_read_gives_no_record_of_any_run(small: Any, tmp_path: Path, how: str) -> None:
    hunt = small.hunt_folder(desk.SMALL)
    runs = small.runs_of(desk.SMALL)
    with made.kept(hunt, small.aside):
        WHOLE_HUNT[how](hunt)
        for run in runs:
            reply = small.preview(run.name)
            assert reply.status == 409 and (reply.json["error"], reply.json["reason"], reply.json["sentence"]) == ("refused", *rules.HUNT_DAMAGED)
        refused_whole(small, desk.SMALL, tmp_path, rules.HUNT_DAMAGED[1], {run.prove_id for run in runs})
    assert small.preview(runs[0].name).status == 200


def twice(run: Path) -> None:
    """One cell twice: a file of the run's rows, there a second time."""
    first = made.parts(run)[0]
    shutil.copy(first, first.with_name("part-99999.parquet"))


#: Each way one run of a hunt is broken, by what is done to the run's folder.
ONE_RUN = {
    "a-file-of-rows-is-no-file-of-rows": lambda run: garbage(made.parts(run)[0]),
    "a-file-of-rows-is-cut-off": lambda run: made.parts(run)[-1].write_bytes(made.parts(run)[-1].read_bytes()[:64]),
    "one-cell-is-there-twice": twice,
}


@pytest.mark.parametrize("stage", ["control", "search"])
@pytest.mark.parametrize("how", list(ONE_RUN))
def test_hr_27_one_broken_run_and_nothing_of_the_hunt_is_written(small: Any, tmp_path: Path, how: str, stage: str) -> None:
    hunt = small.hunt_folder(desk.SMALL)
    runs = {run.stage: run for run in small.runs_of(desk.SMALL)}
    broken, other = runs[stage], runs["search" if stage == "control" else "control"]
    with made.kept(hunt, small.aside):
        ONE_RUN[how](hunt / "store" / broken.prove_id)
        reply = small.preview(broken.name)
        assert reply.status == 409 and (reply.json["error"], reply.json["reason"], reply.json["sentence"]) == ("refused", *rules.HUNT_DAMAGED)
        # The run beside it can be read, and is still not written.
        assert small.preview(other.name).status == 200
        assert refused_whole(small, desk.SMALL, tmp_path, rules.HUNT_DAMAGED[1], {broken.prove_id}) == broken.prove_id
    assert small.preview(broken.name).status == 200


@pytest.mark.parametrize("how", ["no-document", "missing"])
def test_hr_27_a_run_whose_manifest_cannot_be_read_is_named_by_proves_id(small: Any, tmp_path: Path, how: str) -> None:
    """It has no name to ask the server by, so the command says the server's sentence itself."""
    hunt = small.hunt_folder(desk.SMALL)
    runs = {run.stage: run for run in small.runs_of(desk.SMALL)}
    with made.kept(hunt, small.aside):
        manifest = hunt / "store" / runs["search"].prove_id / "manifest.json"
        garbage(manifest) if how == "no-document" else manifest.unlink()
        assert refused_whole(small, desk.SMALL, tmp_path, rules.HUNT_DAMAGED[1], {runs["search"].prove_id}) == runs["search"].prove_id


# ---- HR.28: a hunt that is not whole is written as it is


@pytest.mark.parametrize("label", ["cut in its search", "cut in its shrink", "a confirm with arms missing", "a recheck with one side",
                                   "a rate with a draw missing"])
def test_hr_28_a_cut_hunt_is_written_with_the_rows_that_are_there(journey: Any, label: str) -> None:
    written_as_it_was(journey.cuts[label])


def test_hr_28_each_cut_was_the_cut_it_is_named_for(journey: Any) -> None:
    cuts = journey.cuts
    whole = {run.prove_id: len(run.rows) for label in ("rechecked", "rated") for run in cuts[label].runs}
    search = cuts["cut in its search"]
    assert {run.stage for run in search.runs} == {"control", "search"} and 0 < len(search.stage("search")[0].rows) < whole[f"{f23_journey.HUNT}-search"]
    shrink = cuts["cut in its shrink"]
    assert [len(run.rows) for run in shrink.stage("shrink")] == [1]
    confirm = cuts["a confirm with arms missing"]
    arms = sorted(len(run.rows) for run in confirm.stage("confirm"))
    assert arms == [1, 12] and not confirm.stage("reference")
    assert len(cuts["confirmed"].stage("confirm")) + len(cuts["confirmed"].stage("reference")) > len(arms)
    recheck = {run.prove_id.endswith("-old"): len(run.rows) for run in cuts["a recheck with one side"].stage("recheck")}
    assert recheck == {True: 12, False: 0}
    assert [len(run.rows) for run in cuts["a rate with a draw missing"].runs] == [49] and whole[f"{journey.rate}-rate"] == 50


def test_hr_28_an_arm_with_no_row_is_written_with_none(journey: Any) -> None:
    cut = journey.cuts["a recheck with one side"]
    (empty,) = [run for run in cut.runs if not run.rows]
    _, said, _ = lines_of(cut.done)
    assert said[f"{empty.name}.json"] == ("recheck", 0)
    record = read((cut.folder / f"{empty.name}.json").read_bytes())
    (one,) = record["runs"]
    assert one["rows"] == [] and one["hunt"]["stage"] == "recheck" and one["agent_version"] is None and one["hunt"]["target"] is None
    assert one["tally"] == {"rows": 0, "with_outcome": 0, "no_outcome": 0, "timed_out": 0, "infra": 0, "other": 0}


def test_hr_28_a_recheck_whose_other_side_was_never_begun_is_written_with_the_one(journey: Any, tmp_path: Path) -> None:
    world = journey.world
    hunt = world.hunt_folder(f23_journey.HUNT)
    with made.kept(hunt, world.aside):
        (new,) = [run for run in world.runs_at(f23_journey.HUNT, "recheck") if not run.prove_id.endswith("-old")]
        shutil.rmtree(hunt / "store" / new.prove_id)
        left = world.runs_of(f23_journey.HUNT)
        to = tmp_path / "records"
        done = world.write("--hunt", f23_journey.HUNT, "--to", str(to))
        assert done.returncode == 0, done.stderr
        _, said, _ = lines_of(done)
        assert said == {f"{run.name}.json": (run.stage, len(run.rows)) for run in left}
        assert [stage for stage, _ in said.values()].count("recheck") == 1 and set(files_in(to)) == set(said)


def test_hr_28_a_rate_with_a_draw_taken_out_is_written_with_the_draws_left(journey: Any, tmp_path: Path) -> None:
    world = journey.world
    hunt = world.hunt_folder(journey.rate)
    with made.kept(hunt, world.aside):
        (rate,) = world.runs_of(journey.rate)
        files = made.parts(hunt / "store" / rate.prove_id)
        files[len(files) // 2].unlink()
        (left,) = world.runs_of(journey.rate)
        assert len(left.rows) == 49
        to = tmp_path / "records"
        done = world.write("--hunt", journey.rate, "--to", str(to))
        assert done.returncode == 0, done.stderr
        assert lines_of(done)[1] == {f"{left.name}.json": ("rate", 49)}
        assert len(read((to / f"{left.name}.json").read_bytes())["runs"][0]["rows"]) == 49


def test_hr_28_a_hunt_that_found_nothing_is_written(worlds: Any, tmp_path: Path) -> None:
    world = worlds(settings={"tools": ["empty"], "inputs": ["padded"]})
    said = world.hunt("found-nothing")
    runs = world.runs_of("found-nothing")
    assert {row["outcome"] for run in runs for row in run.rows} == {"ok"} and "nothing found" in said.stdout, said.stdout
    assert not (world.hunt_folder("found-nothing") / "candidates.json").exists()
    done = world.write("--hunt", "found-nothing", "--to", str(tmp_path / "records"))
    assert done.returncode == 0, done.stderr
    assert lines_of(done)[1] == {f"{run.name}.json": (run.stage, len(run.rows)) for run in runs}
    assert {stage for stage, _ in lines_of(done)[1].values()} == {"control", "search"}


def test_hr_28_a_hunt_at_its_limit_is_written(worlds: Any, tmp_path: Path) -> None:
    """The search stops because its runs are used up, with single changes still untried."""
    world = worlds(settings={"runs": 8, "candidates": 1})
    said = world.hunt("at-its-limit")
    runs = world.runs_of("at-its-limit")
    assert sum(len(run.rows) for run in runs) == 8 and re.search(r"[1-9]\d* single changes", said.stdout), said.stdout
    done = world.write("--hunt", "at-its-limit", "--to", str(tmp_path / "records"))
    assert done.returncode == 0, done.stderr
    assert lines_of(done)[1] == {f"{run.name}.json": (run.stage, len(run.rows)) for run in runs}
    for run in runs:
        assert read((tmp_path / "records" / f"{run.name}.json").read_bytes())["runs"][0] == rules.expected_run(run)


# ---- HR.29: every record is fetched before one is written


class Between(http.server.ThreadingHTTPServer):
    """Stands between the command and the local server, and hands every request on as it came but
    the previews it is told to fail: `fail(n)` says what the nth preview gets in place of its answer."""

    def __init__(self, port: int, fail: Any) -> None:
        self.to, self.fail, self.previews = port, fail, 0
        self.count = threading.Lock()
        super().__init__(("127.0.0.1", 0), Handed)
        threading.Thread(target=self.serve_forever, daemon=True).start()


class Handed(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args: Any) -> None:
        pass

    def do_GET(self) -> None:  # noqa: N802 - the handler's own name
        server: Any = self.server
        if self.path.partition("?")[0].endswith("/preview"):
            with server.count:
                server.previews += 1
                failing = server.fail(server.previews)
            if failing == "drop":
                self.connection.close()
                return
            if failing is not None:
                body = json.dumps({"schema": "poisson.api.error/1", "error": "unavailable", "reason": None,
                                   "sentence": "The lab's local server could not answer.", "next": None}).encode()
                self.send_response(failing)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
        onward = http.client.HTTPConnection("127.0.0.1", server.to, timeout=60)
        try:
            onward.request("GET", self.path, headers={key: value for key, value in self.headers.items() if key.lower() != "host"})
            reply = onward.getresponse()
            body = reply.read()
            self.send_response(reply.status)
            for key, value in reply.getheaders():
                if key.lower() not in ("transfer-encoding", "connection", "content-length"):
                    self.send_header(key, value)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        finally:
            onward.close()


def through(world: Any, fail: Any) -> Any:
    """Point the home's address at a stand-in between. The stand-in and what puts the address back."""
    between = Between(world.port, fail)
    address = world.home / "service.address"
    kept = address.read_text(encoding="utf-8")
    address.write_text(kept.replace(str(world.port), str(between.server_address[1])), encoding="utf-8")

    def back() -> None:
        address.write_text(kept, encoding="utf-8")
        between.shutdown()
        between.server_close()

    return between, back


@pytest.mark.parametrize("failing", [500, 503, "drop"])
@pytest.mark.parametrize("at", [2, 3])
def test_hr_29_when_the_server_fails_at_a_later_record_nothing_is_written(journey: Any, tmp_path: Path, failing: Any, at: int) -> None:
    world, to = journey.world, tmp_path / "records"
    between, back = through(world, lambda n: failing if n >= at else None)
    try:
        done = world.write("--hunt", f23_journey.SHRUNK, "--to", str(to))
    finally:
        back()
    assert between.previews >= at, "the command was to ask for each record through the stand-in"
    assert (done.returncode, done.stdout) == (1, "") and done.stderr.startswith("poisson results: ")
    assert not to.exists()
    # And with nothing failing, the same line writes all three.
    between, back = through(world, lambda n: None)
    try:
        assert world.write("--hunt", f23_journey.SHRUNK, "--to", str(to)).returncode == 0
    finally:
        back()
    assert between.previews == 3 and len(files_in(to)) == 3


def test_hr_29_a_kill_while_it_writes_leaves_no_half_record(journey: Any, tmp_path: Path) -> None:
    """Killed at the moment its folder is made, at its first hidden file, and at its first record: whatever
    is then there under a record's name is the whole record."""
    world = journey.world
    whole = {f"{run.name}.json": world.preview(run.name).raw for run in world.runs_of(f23_journey.HUNT)}
    moments = {
        "its folder is there": lambda to: to.exists(),
        "a first file is there": lambda to: to.exists() and any(to.iterdir()),
        "a first record is there": lambda to: to.exists() and any(not path.name.startswith(".") for path in to.iterdir()),
    }
    assert len(whole) > 3
    for index, (moment, seen) in enumerate(moments.items()):
        for again, slowed in enumerate((True, False)):
            to = tmp_path / f"records-{index}-{again}"
            # Slowed, each write of the command's under the folder waits a moment first, so the kill lands while it writes.
            code = kill_at(world, [sys.executable, "-m", "poisson_labs", "results", "write", "--hunt", f23_journey.HUNT, "--to", str(to)],
                           lambda to=to, seen=seen: seen(to), environ={"F23_SLOW_WRITES": f"{to}=0.3"} if slowed else None)
            records = [path for path in to.iterdir() if not path.name.startswith(".")] if to.exists() else []
            if slowed:
                assert code == -signal.SIGKILL and to.exists(), f"the command was to be killed when {moment}: it ended with {code}"
                assert len(records) < len(whole), f"killed when {moment}, and every record was there already"
            for path in records:
                assert path.read_bytes() == whole[path.name], f"killed when {moment}: {path.name} is not the whole record"
    # A folder a kill left is finished by the same line.
    done = world.write("--hunt", f23_journey.HUNT, "--to", str(to))
    assert done.returncode == 0, done.stderr
    assert {name: body for name, body in files_in(to).items() if not name.startswith(".")} == whole


# ---- HR.30: no consent, no send setting, no sign-in, no connection


def signed_in(world: Any, address: str) -> None:
    """A sign-in kept in files in the person's home, as the lab keeps one where there is no keychain."""
    folder = world.person / ".poisson" / "cloud"
    folder.mkdir(parents=True, exist_ok=True)
    folder.chmod(0o700)
    token = "pc_cli_" + "f23" * 13
    account = {"schema": "poisson.lab.cloud_account/1", "address": address, "team": "f23-team", "by": {"id": "mem_f23", "name": "F Twenty-Three"},
               "expires_at": "2099-01-01T12:00:00Z", "signed_in_at": "2026-12-28T12:00:00Z", "kept": "files",
               "token_check": hashlib.sha256(f"{address}\n{token}".encode()).hexdigest(), "cli_ended_at": None}
    for name, text in (("account.json", json.dumps(account)), ("token.cli", token + "\n")):
        (folder / name).write_text(text, encoding="utf-8")
        (folder / name).chmod(0o600)


def the_lab_reads_a_sign_in(world: Any) -> bool:
    """Whether the lab, started as the command is, finds an account and its token kept on this machine."""
    asks = ("from poisson_labs.cloud import _keep; found = _keep.found(); "
            "print('signed in' if found.account is not None and isinstance(found.token, str) and found.token.startswith('pc_cli_') else 'not signed in')")
    done = world.run([sys.executable, "-c", asks])
    assert done.returncode == 0 and done.stdout.strip() in ("signed in", "not signed in"), done.stderr
    return done.stdout.strip() == "signed in"


def consent_line(world: Any, value: bool) -> str:
    return json.dumps({"schema": "poisson.consent/1", "install": world.install, "system_ids": [desk.SYSTEM_ID], "switch": "send", "value": value,
                       "at": "2026-12-28T12:00:00Z", "format": "poisson.api.result/1", "by": "zq-consent-by"}) + "\n"


class Listener:
    """An address nothing may reach: it counts whoever connects."""

    def __init__(self) -> None:
        import socket

        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(8)
        self.sock.settimeout(0.2)
        self.port = self.sock.getsockname()[1]
        self.reached, self.open = 0, True
        threading.Thread(target=self._count, daemon=True).start()

    def _count(self) -> None:
        while self.open:
            try:
                taken, _ = self.sock.accept()
            except OSError:
                continue
            self.reached += 1
            taken.close()

    def close(self) -> None:
        self.open = False
        self.sock.close()


def tree(folder: Path) -> dict[str, bytes]:
    return {str(path.relative_to(folder)): path.read_bytes() for path in sorted(folder.rglob("*")) if path.is_file()} if folder.exists() else {}


#: The `[cloud]` table as a person may have left it. `send` is on, off, not there, and of a wrong type.
SEND = {"absent": None, "on": {"send": True}, "off": {"send": False}, "a-word": {"send": "yes"}, "a-number": {"send": 1}}


@pytest.mark.parametrize("form", ["clear", "keyed"])
def test_hr_30_a_hunts_record_is_the_same_bytes_whatever_consent_send_and_sign_in_say(worlds: Any, tmp_path: Path, form: str) -> None:
    listener = Listener()
    cloud = f"http://127.0.0.1:{listener.port}/api/v1"
    world = worlds(environ={"POISSON_CLOUD_ADDRESS": cloud})
    names = {"tool_names": "keyed", "key_env": desk.NAMES_KEY_ENV} if form == "keyed" else {}
    world.write_setup(**({"cloud": names} if names else {}))
    world.hunt("consent")
    runs = world.runs_of("consent")
    # An ordinary run beside it, whose record does say what was consented to.
    ordinary = lay_ordinary_run(world, KEPT / "begun_0_3_1" / "begun-0-3-1" / "store" / "begun-0-3-1-control")
    (listed,) = world.listed()
    assert ordinary and listed["name"], listed
    assert read(world.preview(listed["name"]).raw)["consent"] == []
    asked = {run.name: world.preview(run.name) for run in runs}
    assert all(reply.status == 200 for reply in asked.values()), f"no record of a hunt's run: {sorted(reply.status for reply in asked.values())}"
    first = {name: reply.raw for name, reply in asked.items()}
    assert all(read(raw)["consent"] == [] and read(raw)["tool_names"] == form for raw in first.values())
    consent = world.folder / ".poisson" / "lab" / "consent.jsonl"
    seen = 0
    try:
        for signed in (False, True):
            if signed:
                signed_in(world, cloud)
            # The lab's own reader of a kept sign-in takes it, or finds none.
            assert the_lab_reads_a_sign_in(world) is signed
            for lines in ("", consent_line(world, True), consent_line(world, True) + consent_line(world, False)):
                if lines:
                    consent.parent.mkdir(parents=True, exist_ok=True)
                    consent.write_text(lines, encoding="utf-8")
                    said = read(world.preview(listed["name"]).raw)["consent"]
                    assert len(said) == lines.count("\n") and said[0]["by"] == "zq-consent-by", "an ordinary run's record was to hold the lines"
                for label, send in SEND.items():
                    world.write_setup(**({"cloud": {**names, **(send or {})}} if names or send else {}))
                    held_before = (tree(world.home / "jobs"), tree(world.folder / ".poisson"), world.api.get("/jobs").raw)
                    to = tmp_path / f"records-{seen}"
                    done = world.write("--hunt", "consent", "--to", str(to))
                    assert done.returncode == 0, f"signed in {signed}, send {label}: {done.stderr}"
                    for run in runs:
                        assert world.preview(run.name).raw == first[run.name] == (to / f"{run.name}.json").read_bytes(), f"signed in {signed}, send {label}"
                    assert (tree(world.home / "jobs"), tree(world.folder / ".poisson"), world.api.get("/jobs").raw) == held_before
                    seen += 1
        assert seen == 30 and b"zq-consent-by" not in b"".join(first.values())
        # No connection but the local server's, by the command or by the server.
        assert listener.reached == 0
        reached = {tuple(address) for address in world.connected()}
        assert reached and {address[1:2] for address in reached} == {(str(world.port),)}, sorted(reached)
        assert {address[0] for address in reached} <= {"127.0.0.1", "localhost", "::1"}
    finally:
        listener.close()


@pytest.mark.parametrize("form", ["clear", "keyed"])
def test_hr_30_the_readers_of_consent_and_of_send_are_never_asked(small: Any, monkeypatch: pytest.MonkeyPatch, form: str) -> None:
    """The server's own builder, in this process, over the small hunt, with the reader of the consent
    lines and every way to the send setting made to raise."""
    from datetime import UTC, datetime

    from poisson_labs.server import _lab as labs
    from poisson_labs.server import _result as results
    from poisson_labs.server import _setup as setups
    from poisson_labs.server import _wire as wire

    class NotToBeRead(AssertionError):
        pass

    class Cloud(dict):  # type: ignore[type-arg]
        """A `[cloud]` table whose `send` raises however it is asked for."""

        def _stop(self, key: Any) -> None:
            if key == "send":
                raise NotToBeRead("the send setting was read")

        def __getitem__(self, key: Any) -> Any:
            self._stop(key)
            return super().__getitem__(key)

        def get(self, key: Any, default: Any = None) -> Any:
            self._stop(key)
            return super().get(key, default)

        def items(self) -> Any:
            raise NotToBeRead("the whole [cloud] table was read")

        values = copy = items  # type: ignore[assignment]

    def no_consent(*args: Any, **kwargs: Any) -> Any:
        raise NotToBeRead("the consent lines were read")

    made_setup = setups.Setup.__init__

    def with_a_cloud_that_raises(self: Any, data: bytes) -> None:
        made_setup(self, data)
        if isinstance(self.table, dict):
            self.table["cloud"] = Cloud(self.table.get("cloud") or {}, send=True)

    small.write_setup(**({"cloud": {"tool_names": "keyed", "key_env": desk.NAMES_KEY_ENV}} if form == "keyed" else {}))
    runs = small.runs_of(desk.SMALL)
    asked = {run.name: small.preview(run.name).raw for run in runs}
    small.down()
    try:
        monkeypatch.setenv(desk.NAMES_KEY_ENV, desk.NAMES_KEY)
        monkeypatch.setattr(setups, "read_consent", no_consent)
        monkeypatch.setattr(setups.Setup, "__init__", with_a_cloud_that_raises)
        lab = labs.Lab(small.home, small.port, lambda: datetime.now(UTC))
        with pytest.raises(NotToBeRead):
            lab.setup_of(small.folder).cloud  # noqa: B018 - the plant is live: the ordinary way to the setting raises
        for run in runs:
            try:
                record = results.preview(lab, run.name, small.sys)
            except wire.Refuse as refused:
                pytest.fail(f"no record of {run.name}: {refused.args}")
            assert record["consent"] == [] and record["tool_names"] == form
            assert json.loads(json.dumps(record, default=str))["runs"][0]["hunt"]["stage"] == run.stage
            assert record["id"] == read(asked[run.name])["id"]
    finally:
        monkeypatch.undo()
        small.write_setup()
        small.up()


# ---- HR.31: what the line may name


def test_hr_31_a_name_that_leaves_the_hunts_folder_names_no_hunt(small: Any, tmp_path: Path) -> None:
    """A copy of a hunt lies beside Break's output folder, where `../` would reach it."""
    outside = small.folder / "zq-outside"
    shutil.copytree(small.hunt_folder(desk.SMALL), outside)
    try:
        for name in ("../zq-outside", "../break-runs/" + desk.SMALL, f"{desk.SMALL}/../{desk.SMALL}", "..", ".", "/" + desk.SMALL,
                     str(small.hunt_folder(desk.SMALL)), desk.SMALL + "/"):
            to = tmp_path / "none"
            done = small.write("--hunt", name, "--to", str(to))
            assert (done.returncode, done.stdout) == (1, ""), name
            assert done.stderr == f"poisson results: there is no hunt named {name} in break-runs.\n"
            assert not to.exists()
    finally:
        shutil.rmtree(outside)


def test_hr_31_a_folder_that_is_no_system_is_said(small: Any, tmp_path: Path) -> None:
    elsewhere = tmp_path / "no-system"
    elsewhere.mkdir()
    done = small.write("--hunt", desk.SMALL, "--to", str(tmp_path / "none"), cwd=elsewhere)
    assert (done.returncode, done.stdout) == (1, "") and done.stderr.startswith("poisson results: ") and done.stderr.count("\n") == 1
    assert not (tmp_path / "none").exists()


WRONG_LINES = {
    "no-option": [],
    "no-folder": ["--hunt", desk.SMALL],
    "no-hunt": ["--to", "records"],
    "the-hunt-twice": ["--hunt", desk.SMALL, "--hunt", desk.SMALL, "--to", "records"],
    "the-folder-twice": ["--hunt", desk.SMALL, "--to", "records", "--to", "records"],
    "an-option-it-has-not": ["--hunt", desk.SMALL, "--to", "records", "--send"],
    "a-word-beside": ["--hunt", desk.SMALL, "--to", "records", "more"],
    "the-hunt-with-no-value": ["--to", "records", "--hunt"],
    "the-folder-with-no-value": ["--hunt", desk.SMALL, "--to"],
}


@pytest.mark.parametrize("words", list(WRONG_LINES))
def test_hr_31_a_wrong_line_exits_2_and_writes_nothing(small: Any, words: str) -> None:
    done = small.write(*WRONG_LINES[words])
    assert (done.returncode, done.stdout) == (2, ""), done.stderr
    assert done.stderr.startswith("poisson results: ") and done.stderr.count("\n") == 1 and done.stderr.rstrip("\n").endswith(f"usage: {USAGE}")
    assert not (small.folder / "records").exists()
