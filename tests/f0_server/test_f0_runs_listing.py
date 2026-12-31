"""Prove's list of a store's runs is kept between answers, and never past a change.

Most of the server's answers need Prove's list of the system's runs, and starting Prove for it
takes a second or more. The server keeps the list it was last given for a store and gives it
again for as long as nothing the list was made from has changed: the store's folders and
files, the `poisson-prove` program, and the environment Prove is started in. The rule that
matters more than the time saved: no answer is made from a list that is older than the store.

Each test here changes the store one way, as something outside the server would, and holds the
next answer to the store as it then stands. They ask the server's own function for the list,
with a stand-in `poisson-prove` on `PATH` that lists the store's run folders, writes down each
time it is started, and can be told to fail or to print something else.
"""

from __future__ import annotations

import json
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any

import pytest

import f0_support  # noqa: F401 - puts the lab's source on the path, as every file of this folder does

PROVE = '''#!{python}
import json, os, sys, time
home = os.environ["LISTING_HOME"]
store = sys.argv[sys.argv.index("--store") + 1]
with open(os.path.join(home, "started"), "a") as f:
    f.write(store + "\\n")
first = os.path.join(home, "first.py")
if os.path.isfile(first):
    with open(first) as f:
        exec(f.read())
runs = []
for name in sorted(os.listdir(store), reverse=True):
    file = os.path.join(store, name, "manifest.json")
    if os.path.isfile(file):
        with open(file) as f:
            held = json.load(f)
        with open(os.path.join(store, name, "rows.jsonl")) as f:
            rows = len(f.read().splitlines())
        runs.append({{"number": len(runs) + 1, "run_id": name, "status": held["status"], "rows": rows, "note": held.get("note")}})
during = os.path.join(home, "during.py")
if os.path.isfile(during):
    with open(during) as f:
        exec(f.read())
if os.path.isfile(os.path.join(home, "slow")):
    time.sleep(0.4)
if os.path.isfile(os.path.join(home, "fail")):
    sys.stderr.write("error: the store could not be read\\n")
    sys.exit(1)
say = os.path.join(home, "say")
if os.path.isfile(say):
    with open(say) as f:
        sys.stdout.write(f.read())
    sys.exit(0)
print(json.dumps({{"schema": "{schema}", "verdict": "ok", "sentence": str(len(runs)) + " runs", "store": store, "runs": runs, "next": []}}))
'''


class World:
    """A folder of systems, each with a store, and the stand-in Prove that lists them."""

    def __init__(self, tmp: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        import importlib

        self.tools = importlib.import_module("poisson_labs.server._tools")
        self.wire = importlib.import_module("poisson_labs.server._wire")
        self.tmp, self.home, self.bin = tmp, tmp / "home", tmp / "bin"
        self.home.mkdir()
        self.bin.mkdir()
        self.monkeypatch = monkeypatch
        self.install()
        monkeypatch.setattr("poisson_labs._tools.script_folder", lambda: str(self.bin))
        monkeypatch.setenv("PATH", str(self.bin) + os.pathsep + os.environ.get("PATH", ""))
        monkeypatch.setenv("LISTING_HOME", str(self.home))
        monkeypatch.delenv("POISSON_PROVE_STORE", raising=False)

    def install(self, schema: str = "poisson-prove.runs/1") -> None:
        """Put the stand-in on `PATH`, as an install of Prove puts its command there."""
        command = self.bin / "poisson-prove"
        fresh = self.bin / "poisson-prove.new"
        fresh.write_text(PROVE.format(python=sys.executable, schema=schema), encoding="utf-8")
        fresh.chmod(0o755)
        os.replace(fresh, command)

    def system(self, name: str = "one", runs: tuple[str, ...] = ("run-a", "run-b")) -> Path:
        folder = self.tmp / name
        (folder / "prove-runs").mkdir(parents=True)
        for run in runs:
            self.write_run(folder, run)
        return folder

    def write_run(self, folder: Path, run: str, *, status: str = "complete", rows: int = 3, note: str = "first") -> Path:
        at = folder / "prove-runs" / run
        at.mkdir(exist_ok=True)
        (at / "manifest.json").write_text(json.dumps({"status": status, "note": note}), encoding="utf-8")
        (at / "rows.jsonl").write_text("".join(json.dumps({"row": n}) + "\n" for n in range(rows)), encoding="utf-8")
        return at

    def listed(self, folder: Path) -> dict[str, dict]:
        """The server's list for the system: each run's entry by its id."""
        return {entry["run_id"]: entry for entry in self.tools.runs_document(folder)["runs"]}

    def started(self) -> int:
        """How many times Prove has been started."""
        file = self.home / "started"
        return len(file.read_text(encoding="utf-8").splitlines()) if file.is_file() else 0

    def coarse(self) -> None:
        """Read every file's times as a disk that stamps whole seconds gives them."""
        real = self.tools.store_lstat

        class Stamped:
            def __init__(self, held: os.stat_result) -> None:
                self.st_mode, self.st_size, self.st_ino = held.st_mode, held.st_size, held.st_ino
                self.st_mtime_ns = held.st_mtime_ns // 1_000_000_000 * 1_000_000_000
                self.st_ctime_ns = held.st_ctime_ns // 1_000_000_000 * 1_000_000_000

        self.monkeypatch.setattr(self.tools, "store_lstat", lambda path, *a, **k: Stamped(real(path, *a, **k)))

    def later(self, seconds: float = 10.0) -> None:
        """Let time pass, as the server's clock for a store's files tells it: every file now in
        a store was last written `seconds` ago or more."""
        clock = self.tools.store_clock
        self.monkeypatch.setattr(self.tools, "store_clock", lambda: clock() + int(seconds * 1e9))


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> World:
    return World(tmp_path, monkeypatch)


# ================================================================ what the keeping is for

def test_an_unchanged_store_is_listed_once_however_many_answers_need_it(world: World) -> None:
    """Eleven answers on a store nothing has touched start Prove once: at once, ten seconds
    later and an hour later. The first answer finds the store just written, waits the moment
    it takes for its files to stop being fresh, and keeps the list it is then given."""
    folder = world.system()
    first = world.listed(folder)
    assert set(first) == {"run-a", "run-b"} and world.started() == 1
    for _ in range(4):
        assert world.listed(folder) == first
    world.later()
    for _ in range(5):
        assert world.listed(folder) == first
    world.later(3600)
    assert world.listed(folder) == first
    assert world.started() == 1, f"Prove was started {world.started()} times for one unchanged store"


def test_on_a_disk_that_stamps_whole_seconds_a_fresh_store_is_listed_every_time(world: World) -> None:
    """On a disk whose clock ticks in whole seconds, a store written less than two seconds ago
    cannot be vouched for by its times: every answer lists it. Once it is older, the list is
    kept."""
    folder = world.system()
    world.coarse()
    first = world.listed(folder)
    assert world.listed(folder) == first and world.started() == 2, "a list of a fresh store was kept"
    world.later()
    assert world.listed(folder) == first and world.started() == 3
    assert world.listed(folder) == first and world.started() == 3, "a settled store was listed again"


def test_on_such_a_disk_a_file_written_twice_in_one_second_is_read_again(world: World) -> None:
    """Two writings of a file inside one tick of a coarse clock leave the same size and the
    same times. The first list was not kept, so the second writing is in the next answer."""
    folder = world.system()
    world.coarse()
    file = folder / "prove-runs" / "run-a" / "manifest.json"
    if time.time() % 1 > 0.3:
        time.sleep(1.02 - time.time() % 1)              # both writings early in one second
    world.write_run(folder, "run-a")
    assert world.listed(folder)["run-a"]["note"] == "first"
    before = world.tools.tree_scan(folder / "prove-runs")
    file.write_text(json.dumps({"status": "complete", "note": "other"}), encoding="utf-8")
    assert world.listed(folder)["run-a"]["note"] == "other"
    if world.tools.tree_scan(folder / "prove-runs")[0] != before[0]:
        pytest.skip("the second fell across the two writings: the times moved, which this test is not about")


def test_each_answer_has_a_document_of_its_own(world: World) -> None:
    """What one answer does to its document does not reach the next answer's."""
    folder = world.system()
    one = world.tools.runs_document(folder)
    one["runs"].clear()
    one["schema"] = "spoiled"
    for _ in range(3):
        two = world.tools.runs_document(folder)
        assert two["schema"] == "poisson-prove.runs/1" and len(two["runs"]) == 2
        two["runs"].clear()
        two["schema"] = "spoiled"


def test_with_no_store_there_is_no_run_and_prove_is_not_started(world: World) -> None:
    folder = world.tmp / "bare"
    folder.mkdir()
    assert world.tools.runs_document(folder) == {"runs": []} and world.started() == 0
    (folder / "prove-runs").mkdir()
    world.write_run(folder, "run-new")
    assert set(world.listed(folder)) == {"run-new"}, "a store made after the first answer was not listed"


# ================================================================ each way a store changes

@pytest.mark.parametrize("settled", [False, True], ids=["fresh files", "settled files"])
def test_a_run_another_process_writes_is_listed_at_the_next_answer(world: World, settled: bool) -> None:
    folder = world.system()
    assert set(world.listed(folder)) == {"run-a", "run-b"}
    if settled:
        world.later()
        world.listed(folder)
    world.write_run(folder, "run-c")
    assert set(world.listed(folder)) == {"run-a", "run-b", "run-c"}


@pytest.mark.parametrize("settled", [False, True], ids=["fresh files", "settled files"])
def test_a_deleted_run_is_gone_at_the_next_answer(world: World, settled: bool) -> None:
    import shutil

    folder = world.system()
    assert "run-b" in world.listed(folder)
    if settled:
        world.later()
        world.listed(folder)
    shutil.rmtree(folder / "prove-runs" / "run-b")
    assert set(world.listed(folder)) == {"run-a"}


def test_a_run_still_being_written_is_listed_as_it_stands_each_time(world: World) -> None:
    """A run that gains rows, then is marked complete, is listed with each change."""
    folder = world.system(runs=("run-a",))
    world.write_run(folder, "run-live", status="partial", rows=1)
    assert int(world.listed(folder)["run-live"]["rows"]) == 1
    for rows in (2, 3, 4):
        with open(folder / "prove-runs" / "run-live" / "rows.jsonl", "a", encoding="utf-8") as out:
            out.write(json.dumps({"row": rows}) + "\n")
        assert int(world.listed(folder)["run-live"]["rows"]) == rows
    world.write_run(folder, "run-live", status="complete", rows=4)
    assert world.listed(folder)["run-live"]["status"] == "complete"


def test_a_file_changed_in_place_with_its_size_and_time_put_back_is_read_again(world: World) -> None:
    """A manifest rewritten with the same number of bytes, and its time of last change set back
    to what it was, is still a changed file: the list is made again."""
    folder = world.system()
    file = folder / "prove-runs" / "run-a" / "manifest.json"
    assert world.listed(folder)["run-a"]["note"] == "first"
    world.later()
    assert world.listed(folder)["run-a"]["note"] == "first"
    held = file.stat()
    file.write_text(json.dumps({"status": "complete", "note": "other"}), encoding="utf-8")
    os.utime(file, ns=(held.st_atime_ns, held.st_mtime_ns))
    assert file.stat().st_size == held.st_size and file.stat().st_mtime_ns == held.st_mtime_ns
    assert world.listed(folder)["run-a"]["note"] == "other"


def test_a_store_that_changes_while_prove_lists_it_is_listed_again(world: World) -> None:
    """A run written while Prove is reading the store may or may not be in that list. The list
    is given once and not kept, so the next answer holds the run."""
    folder = world.system()
    new = folder / "prove-runs" / "run-late"
    (world.home / "during.py").write_text(
        "import pathlib\n"
        f"new = pathlib.Path({str(new)!r})\n"
        "if not new.exists():\n"
        "    new.mkdir()\n"
        "    (new / 'manifest.json').write_text('{\"status\": \"complete\"}')\n"
        "    (new / 'rows.jsonl').write_text('')\n", encoding="utf-8")
    assert "run-late" not in world.listed(folder)
    assert "run-late" in world.listed(folder)


def test_a_run_that_comes_and_goes_while_prove_lists_is_not_kept(world: World) -> None:
    """A run folder made after the server looked at the store and gone again before Prove
    ended: Prove listed it, and the store's folders and files are as they were before. The
    store's folder itself says something was made and removed in it, so the list is given once
    and not kept: the next answer does not hold a run that is not there."""
    folder = world.system()
    ghost = folder / "prove-runs" / "run-ghost"
    (world.home / "first.py").write_text(
        "import pathlib\n"
        f"ghost = pathlib.Path({str(ghost)!r})\n"
        "ghost.mkdir()\n"
        "(ghost / 'manifest.json').write_text('{\"status\": \"complete\"}')\n"
        "(ghost / 'rows.jsonl').write_text('')\n", encoding="utf-8")
    (world.home / "during.py").write_text(f"import shutil\nshutil.rmtree({str(ghost)!r})\n", encoding="utf-8")
    world.listed(folder)
    (world.home / "first.py").unlink()
    (world.home / "during.py").unlink()
    assert not ghost.exists()
    assert set(world.listed(folder)) == {"run-a", "run-b"}, "a run that is gone is still listed"


def test_a_store_with_a_link_in_it_is_listed_every_time(world: World) -> None:
    """A run folder that is a link leads outside the store, where the server does not look:
    the list of such a store is never kept."""
    folder = world.system(runs=("run-a",))
    outside = world.write_run(world.system("elsewhere", runs=()), "run-out")
    (folder / "prove-runs" / "run-linked").symlink_to(outside, target_is_directory=True)
    assert world.listed(folder)["run-linked"]["note"] == "first"
    world.later()
    assert world.listed(folder)["run-linked"]["note"] == "first"
    (outside / "manifest.json").write_text(json.dumps({"status": "complete", "note": "other"}), encoding="utf-8")
    assert world.listed(folder)["run-linked"]["note"] == "other"


# ================================================================ two systems on one server

def test_two_systems_each_have_their_own_list(world: World) -> None:
    """One system's list is never given for the other, and a change to one store leaves the
    other's list kept."""
    one, two = world.system("one", runs=("run-a",)), world.system("two", runs=("run-x", "run-y"))
    assert set(world.listed(one)) == {"run-a"} and set(world.listed(two)) == {"run-x", "run-y"}
    world.later()
    assert set(world.listed(one)) == {"run-a"} and set(world.listed(two)) == {"run-x", "run-y"}
    before = world.started()
    world.write_run(two, "run-z")
    assert set(world.listed(one)) == {"run-a"}
    assert world.started() == before, "a change to another system's store listed this one again"
    assert set(world.listed(two)) == {"run-x", "run-y", "run-z"}
    assert set(world.listed(one)) == {"run-a"}


def test_two_systems_with_stores_that_look_alike_are_not_mixed_up(world: World) -> None:
    """Two stores with the same run names, sizes and notes hold different stores' paths."""
    one, two = world.system("one"), world.system("two")
    assert world.tools.runs_document(one)["store"] != world.tools.runs_document(two)["store"]
    assert world.tools.runs_document(one)["store"].startswith(str(one))
    assert world.tools.runs_document(two)["store"].startswith(str(two))


# ================================================================ a listing that fails

def test_a_listing_that_fails_is_not_kept(world: World) -> None:
    """Prove fails once: that answer is refused, and the next is the store's list."""
    folder = world.system()
    (world.home / "fail").write_text("", encoding="utf-8")
    with pytest.raises(world.wire.Refuse) as refused:
        world.tools.runs_document(folder)
    assert refused.value.reason == "tool_failed"
    (world.home / "fail").unlink()
    assert set(world.listed(folder)) == {"run-a", "run-b"}


@pytest.mark.parametrize("said", ["not a document", json.dumps(["a", "list"]), json.dumps({"schema": "poisson-prove.runs/1", "runs": "none"}),
                                  json.dumps({"schema": "poisson-prove.runs/9", "runs": []}), json.dumps({"schema": "other/1", "runs": []})],
                         ids=["no document", "a list", "runs not a list", "a newer schema", "another schema"])
def test_an_answer_that_is_not_the_runs_document_is_not_kept(world: World, said: str) -> None:
    folder = world.system()
    (world.home / "say").write_text(said, encoding="utf-8")
    for _ in range(2):
        with pytest.raises(world.wire.Refuse):
            world.tools.runs_document(folder)
    assert world.started() == 2, "a refused listing was kept and given again"
    (world.home / "say").unlink()
    assert set(world.listed(folder)) == {"run-a", "run-b"}


def test_a_failure_after_a_change_does_not_bring_back_the_older_list(world: World) -> None:
    """A list is kept; the store changes; Prove then fails. The answer is the refusal, not the
    list of the store as it was."""
    folder = world.system()
    assert set(world.listed(folder)) == {"run-a", "run-b"}
    world.write_run(folder, "run-c")
    (world.home / "fail").write_text("", encoding="utf-8")
    for _ in range(2):
        with pytest.raises(world.wire.Refuse):
            world.tools.runs_document(folder)
    (world.home / "fail").unlink()
    assert set(world.listed(folder)) == {"run-a", "run-b", "run-c"}


def test_prove_taken_away_is_said_though_a_list_is_kept(world: World) -> None:
    folder = world.system()
    assert world.listed(folder)
    (world.bin / "poisson-prove").unlink()
    world.monkeypatch.setenv("PATH", str(world.bin))
    with pytest.raises(world.wire.Refuse) as refused:
        world.tools.runs_document(folder)
    assert refused.value.reason == "prove_missing"


# ================================================================ what else a list is made from

def test_another_prove_on_path_is_asked_for_its_own_list(world: World) -> None:
    """After Prove is installed again, the list is Prove's as it now is: here the new one
    prints a schema this server does not read, and the answer says so."""
    folder = world.system()
    assert world.listed(folder)
    world.later()
    assert world.listed(folder)
    world.install(schema="poisson-prove.runs/2")
    with pytest.raises(world.wire.Refuse) as refused:
        world.tools.runs_document(folder)
    assert refused.value.reason == "tool_too_new"
    world.install()
    assert set(world.listed(folder)) == {"run-a", "run-b"}


@pytest.mark.parametrize(("printed", "reason"), [
    ({"schema": "poisson-prove.runs/2", "items": []}, "tool_too_new"), ({"schema": "poisson-prove.runs/2"}, "tool_too_new"),
    ({"schema": "poisson-prove.runs/2", "runs": {}}, "tool_too_new"), ({"schema": "poisson-prove.runs/2", "runs": []}, "tool_too_new"),
    ({"schema": "another.runs/1", "items": []}, "schema"), ({"schema": "poisson-prove.runs/1", "items": []}, "tool_failed"),
    ({"items": []}, "tool_failed"), ([], "tool_failed")])
def test_a_list_says_its_version_before_its_body_is_read(world: World, printed: Any, reason: str) -> None:
    """A newer Prove's list may hold other fields. It is still a newer version's list, and the
    answer says so, with what to do: it is never told as a command that failed."""
    folder = world.system()
    (world.home / "say").write_text(json.dumps(printed), encoding="utf-8")
    with pytest.raises(world.wire.Refuse) as refused:
        world.tools.runs_document(folder)
    assert refused.value.reason == reason
    if reason == "tool_too_new":
        assert "poisson-prove" in str(refused.value.sentence) or "Prove" in str(refused.value.sentence)


def test_a_changed_environment_is_asked_again(world: World) -> None:
    folder = world.system()
    assert world.listed(folder)
    world.later()
    assert world.listed(folder)
    before = world.started()
    world.monkeypatch.setenv("LISTING_FLAVOUR", "another")
    assert world.listed(folder) and world.started() == before + 1


# ================================================================ answers at the same moment

def test_answers_at_the_same_moment_share_one_listing(world: World) -> None:
    """Eight answers that need the list at once start Prove once between them, and each gets
    the whole list."""
    folder = world.system()
    (world.home / "slow").write_text("", encoding="utf-8")
    got: list[Any] = []

    def ask() -> None:
        try:
            got.append(set(world.listed(folder)))
        except Exception as error:  # noqa: BLE001 - kept for the assertion below
            got.append(error)

    threads = [threading.Thread(target=ask) for _ in range(8)]
    began = time.monotonic()
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    assert got == [{"run-a", "run-b"}] * 8, got
    assert world.started() <= 2, f"eight answers at once started Prove {world.started()} times ({time.monotonic() - began:.1f} s)"
