"""The demo that stays: `poisson demo`, or `poisson look --demo`, with no `--work`.

Run with no work folder, the demo is laid down in a folder of its own inside the folder the
command runs in, registered with the lab on this machine, and left there with its runs, on the
lab's local server, which goes on serving after the command so that the page it ends on, the
dashboard and a coding agent have a system to act on. The command's closing says how to run it
again (delete the folder) and how to stop the server. With `--work` the demo is the throwaway
`test_kd_look_demo.py` holds.

The command asks nothing on the demo's free replay, so a person stops it with Ctrl-C: in the
baseline's run, in the comparison's, or (held there by these tests) before a run starts. The
folder then stays as far as the demo got, and the next run goes on from there.

Each test runs the look at a pseudo-terminal on a machine made up for it (`kd_look.Looker`): the
fixture demo installed, this folder's stand-in Prove, a stand-in browser, the lab's server on a
port of the test's own, the network made to raise and no key variable set. Nothing is called and
nothing is spent.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import sysconfig
import time
from pathlib import Path
from typing import Any

import pytest

import kd_demo as kd
import kd_look as lk
import kd_support as s

if str(s.REPO / "tests") not in sys.path:
    sys.path.insert(0, str(s.REPO / "tests"))           # the port helper the test folders share
import lab_ports  # noqa: E402

samples, lookers = lk.make_fixtures()

UP = "poisson up"
INSTALL_FOR_AN_AGENT = "poisson mcp install --for claude-code"
PIP_INSTALL = "pip install poisson-labs"


def look() -> Any:
    return s.lab(s.LOOK)


def env_of(looker: Any, **more: str) -> dict[str, str]:
    """The person's environment on a machine of `staying`: the lab's server is on its own port."""
    return looker.env(netoff=True, **{lab_ports.TEST_PORT_VARIABLE: str(looker.port)}, **more)


class Kept:
    """One `poisson look --demo` at a terminal, with no work folder, in a folder of the person's."""

    def __init__(self, looker: Any, *, cwd: Path | None = None, env: dict | None = None) -> None:
        self.looker = looker
        self.cwd = cwd or looker.tmp / "projects"
        self.cwd.mkdir(exist_ok=True)
        self.temp = sorted(os.listdir(looker.temp))
        self.term = looker.terminal("--demo", cwd=self.cwd, env=env or env_of(looker))

    def end(self, seconds: float = 180.0) -> int | None:
        """The exit code once the command ends by itself. A command that asks `Run it? [y/N]`
        fails the test at once."""
        return lk.ended_unasked(self.term, seconds)

    @property
    def text(self) -> str:
        return self.term.text

    def lines(self) -> list[str]:
        return [line.strip() for line in self.text.splitlines() if line.strip()]

    def shown(self) -> Any:
        return kd.Shown(self.text)


def system_of(fixture_demo: Any) -> str:
    return str(fixture_demo.manifest["system"])


def lab_home(looker: Any) -> Path:
    return looker.home / ".poisson" / "lab"


def replays(looker: Any) -> list[dict]:
    return [s.read_json(p) for p in sorted((lab_home(looker) / "jobs").glob("*/replay.json"))]


def nothing_runs(looker: Any, before_temp: list[str]) -> list[str]:
    """What a look that keeps its demo may not leave: a process of a run, a listening port that
    is not the lab's own server, or anything in the temporary folder."""
    wrong = [f"the temporary folder holds {name}" for name in sorted(os.listdir(looker.temp)) if name not in before_temp]
    deadline = time.monotonic() + 3.0
    while any(lk.alive(p) for p in looker.pids()) and time.monotonic() < deadline:
        time.sleep(0.1)
    wrong += [f"a process the look started still runs: {p}" for p in looker.pids() if lk.alive(p)]
    ports = sorted({int(r["port"]) for r in looker.requests() if r.get("host") in ("127.0.0.1", "localhost", "::1")})
    wrong += [f"a port the look used still listens: {p}" for p in ports if p != looker.port and lk.port_listens(p)]
    return wrong


def under_way(looker: Any, demo: Kept, run: int = 1) -> bool:
    """Whether the demo's first run (or its second) has reached Prove and written its first event."""
    events = [p for root in (lab_home(looker), demo.cwd) for p in root.rglob("events.jsonl")]
    return len(looker.sweeps(dry=False)) == run and len(events) >= run


def slowed(looker: Any, slow: bool) -> None:
    """Each conversation of a run takes some seconds (a run of some twenty), or none."""
    (looker.standin / "f11.json").write_text(json.dumps({"delay_ms": 4000} if slow else {}), encoding="utf-8")


def stopped_in(looker: Any, run: int, **how: Any) -> Kept:
    """The demo stopped with Ctrl-C while its baseline (1) or its comparison (2) runs."""
    slowed(looker, True)
    demo = Kept(looker, **how)
    lk.unasked(demo.term, lambda: under_way(looker, demo, run), 150)
    demo.term.interrupt()
    assert demo.term.end(90) == 130, demo.text[-1200:]
    slowed(looker, False)
    return demo


def laid_and_stopped(looker: Any) -> Kept:
    """The demo laid down and stopped with Ctrl-C before its first run: the command is held just
    before it asks for the baseline's plan, and stopped there."""
    hold = looker.control / "hold-1"
    hold.write_text("", encoding="utf-8")
    demo = Kept(looker, env=env_of(looker, KD_LOOK_HOLD=kd.PLAN_MADE_AT))
    mark = looker.control / "held-1"
    lk.drain_until(demo.term, lambda: mark.exists() or demo.term.child.poll() is not None, 120)
    assert mark.exists(), f"the command ended before it asked for its first plan:\n{demo.text[-2500:]}"
    demo.term.interrupt()
    assert demo.term.end(60) == 130, demo.text[-1200:]
    hold.unlink(missing_ok=True)
    mark.unlink(missing_ok=True)
    assert looker.sweeps(dry=False) == []
    return demo


def run_through(looker: Any, **how: Any) -> Kept:
    """The demo run to its end, with nothing typed."""
    demo = Kept(looker, **how)
    assert demo.end() == 0, demo.text[-2500:]
    assert s.RUN_IT not in demo.text, "the demo's own command asked before a free replay"
    return demo


def pages_opened(looker: Any) -> list[str]:
    """Each page the command gave the browser, without the one-time code it is opened with."""
    return [" ".join(one["argv"]).split("?")[0] for one in looker.opened()]


def already_done(shown: Any, *steps: int) -> bool:
    return all("already done" in shown.flat(n).lower() for n in steps)


def down(looker: Any, env: dict[str, str]) -> None:
    subprocess.run([sys.executable, "-m", "poisson_labs", "down"], env=env, cwd=str(looker.tmp), capture_output=True, timeout=90, check=False)


@pytest.fixture
def staying(lookers: Any) -> Any:
    """`staying()` makes a machine for a demo that stays: the lab's local server, which the
    command leaves serving, is on a port of the test's own and is stopped when the test ends."""
    made: list[Any] = []

    def make() -> Any:
        looker = lookers(with_demo=True)
        looker.port = lab_ports.lab_port()
        made.append(looker)
        return looker

    yield make
    for looker in made:
        down(looker, env_of(looker))


# ================================================================ the folder stays

@pytest.mark.chat
def test_with_no_work_folder_the_demo_stays_where_the_command_was_run(staying: Any, fixture_demo: Any) -> None:
    """When the command ends the demo's folder is still there, inside the folder the command ran
    in and named for the demo's system: a checkout with its demo record and the demo's one edit
    in its tree. The closing names the folder as the thing to delete to run the demo again,
    gives the address of the change's page on the server it leaves serving, says how to stop
    that server, and names the next commands. It does not say a folder was removed. No run's
    process is left, and the temporary folder holds nothing new."""
    looker = staying()
    installed = s.snapshot(fixture_demo.site)
    demo = run_through(looker)
    folder = demo.cwd / system_of(fixture_demo)
    assert folder.is_dir() and (folder / ".git").is_dir() and (folder / "poisson.toml").is_file(), os.listdir(demo.cwd)
    assert os.listdir(demo.cwd) == [folder.name], f"the look wrote more than the demo's folder: {os.listdir(demo.cwd)}"
    record = s.read_json(folder / ".poisson" / "lab" / "demo.json")
    assert record["schema"] == s.RECORD_SCHEMA and record["change_applied_at"], record
    assert s.REMOVED not in demo.lines(), "a demo that stays is not said to be removed"
    shown = demo.shown()
    assert "WORSE" in shown.flat(6), "the verdict is printed before the closing"
    closing = " ".join(" ".join(shown.closing).split())
    assert shown.closing, f"the command did not end on its closing:\n{demo.text[-1500:]}"
    assert re.search(rf"delete \./{re.escape(folder.name)}\b", closing), closing
    address, port, system, _ = shown.address()
    assert (port, system) == (looker.port, folder.name), address
    assert kd.STILL_UP in closing and lk.port_listens(looker.port), "the closing says the server is running, and it is"
    assert "poisson look" in closing and "poisson init" in closing and kd.SET_THIS_REPO_UP in closing, closing
    assert pages_opened(looker) == [address], pages_opened(looker)
    assert not list(demo.cwd.rglob("*.jsonl.gz")), "the tapes were copied"
    assert s.moved(installed, s.snapshot(fixture_demo.site)) == [], "the installed demo was written"
    assert nothing_runs(looker, demo.temp) == []


@pytest.mark.chat
def test_the_demo_that_stays_is_registered_with_the_lab_and_its_runs_are_recorded(staying: Any, fixture_demo: Any) -> None:
    """The lab's home on this machine (`~/.poisson/lab`) holds the demo's system, pointing at the
    folder, and the two runs' jobs, each replayed with no miss. Both runs were asked of Prove
    once, and the network made to raise saw no call."""
    looker = staying()
    demo = run_through(looker)
    name = system_of(fixture_demo)
    pointer = s.read_json(lab_home(looker) / "systems" / f"{name}.json")
    assert os.path.realpath(pointer["folder"]) == os.path.realpath(demo.cwd / name), pointer
    held = replays(looker)
    assert len(held) == 2, f"the lab's home holds {len(held)} replayed runs"
    assert all(one["misses"] == [] and one["unconsumed"] == [] and one["judge_served"] is False for one in held), held
    assert len(looker.sweeps(dry=False)) == 2 and len(looker.printed("diff")) == 1
    assert s.left(looker.netoff_log) == []
    hosts = {r["host"] for r in looker.requests()}
    assert hosts <= {"127.0.0.1", "localhost", "::1"}, hosts


@pytest.mark.chat
def test_run_again_where_both_runs_are_recorded_it_runs_nothing_more(staying: Any, fixture_demo: Any) -> None:
    """Run a second time in the same folder, and from inside the demo's own folder, the command
    finds the demo it laid down, says it has already run there, and prints its result again:
    step 6 and the closing from the recorded comparison, and no other step. It asks nothing and
    starts nothing. At a terminal it opens the change's page again. Inside its own folder it
    calls the folder "this folder", and the result reads the same otherwise."""
    looker = staying()
    first = run_through(looker)
    folder = first.cwd / system_of(fixture_demo)
    result = [line for line in first.shown().steps[6] if line.strip()]
    for cwd in (first.cwd, folder):
        named = "this folder" if cwd == folder else f"./{folder.name}"
        done = looker.run("--demo", cwd=cwd, env=env_of(looker))
        assert done.code == 0, done.text[-1500:]
        shown = kd.Shown(done.out)
        assert f"This demo has already run in {named}. Here is its result again." in " ".join(done.out.split()), done.out[:1500]
        assert sorted(shown.steps) == [6], f"a step other than the result was printed again: {shown.headings}"
        assert shown.flat(6) == " ".join(" ".join(result).split()).replace(f"./{folder.name}", named), "the result printed again is not the first run's"
        if cwd == first.cwd:
            assert [line for line in shown.steps[6] if line.strip()] == result, "the result is laid out another way"
        assert shown.address()[1:3] == (looker.port, folder.name) and kd.OPEN_IT in " ".join(shown.closing)
        assert s.RUN_IT not in done.out
    assert len(looker.opened()) == 1, "with no terminal the page was opened"
    again = run_through(looker)
    assert sorted(again.shown().steps) == [6] and kd.OPENING_IT in " ".join(again.shown().closing), again.text[-1500:]
    assert pages_opened(looker) == [first.shown().address()[0]] * 2, pages_opened(looker)
    assert len(looker.sweeps(dry=False)) == 2 and len(looker.printed("diff")) == 1, "a run was started again"
    assert sorted(os.listdir(folder.parent)) == [folder.name] and not (folder / folder.name).exists()


@pytest.mark.chat
def test_ctrl_c_in_the_comparison_keeps_the_baseline_and_the_next_run_goes_on_from_there(staying: Any, fixture_demo: Any) -> None:
    """Ctrl-C while the comparison runs ends the command with the folder kept and its baseline
    recorded. Run again, the command says the first three steps are already done, runs the
    comparison alone with no question, and prints the verdict."""
    looker = staying()
    demo = stopped_in(looker, 2)
    assert look().STAYS in demo.lines() and looker.printed("diff") == [], demo.text[-1200:]
    before = len(looker.sweeps(dry=False))
    again = run_through(looker)
    shown = again.shown()
    assert already_done(shown, 1, 2, 3), f"the steps that had finished are not said to be done:\n{again.text[:3000]}"
    assert len(looker.sweeps(dry=False)) == before + 1, "more than the comparison was run"
    assert "--pair-with" in looker.sweeps(dry=False)[-1]
    assert "WORSE" in shown.flat(6) and len(looker.printed("diff")) == 1


@pytest.mark.chat
def test_ctrl_c_in_the_baseline_keeps_the_folder_and_the_next_run_starts_at_the_baseline(staying: Any, fixture_demo: Any) -> None:
    """Ctrl-C while the baseline runs records no run; the folder stays as laid down, and the next
    run says the first two steps are already done, then runs the baseline and the comparison."""
    looker = staying()
    demo = stopped_in(looker, 1)
    folder = demo.cwd / system_of(fixture_demo)
    assert folder.is_dir() and looker.printed("diff") == [] and look().STAYS in demo.lines()
    assert s.read_json(folder / ".poisson" / "lab" / "demo.json")["change_applied_at"] is None
    before = len(looker.sweeps(dry=False))
    again = run_through(looker)
    shown = again.shown()
    assert already_done(shown, 1, 2) and not already_done(shown, 3), again.text[:3000]
    assert len(looker.sweeps(dry=False)) == before + 2 and "WORSE" in shown.flat(6)


@pytest.mark.chat
def test_deleted_and_run_again_the_demo_starts_from_the_beginning(staying: Any, fixture_demo: Any) -> None:
    """The demo's folder is the person's to delete. Deleted and run again, in the same folder or
    in another, the demo is laid down anew and runs whole: the baseline, the demo's one edit made
    after it, and the comparison's verdict. The runs of the deleted copy do not count as this
    copy's."""
    looker = staying()
    first = run_through(looker)
    name = system_of(fixture_demo)
    for cwd in (first.cwd, looker.tmp / "another"):
        for folder in (first.cwd / name, looker.tmp / "another" / name):
            shutil.rmtree(folder, ignore_errors=True)
        before = len(looker.sweeps(dry=False))
        again = run_through(looker, cwd=cwd)
        shown = again.shown()
        assert sorted(shown.steps) == [1, 2, 3, 4, 5, 6], shown.headings
        change = fixture_demo.manifest["change"]
        assert change["label"] in shown.flat(4) and change["file"] in shown.flat(4), f"the demo's edit was not made on the copy laid again:\n{again.text[-2000:]}"
        assert "WORSE" in shown.flat(6) and "has already run" not in again.text and "already done" not in again.text.lower()
        assert len(looker.sweeps(dry=False)) == before + 2
        assert s.read_json((cwd / name) / ".poisson" / "lab" / "demo.json")["change_applied_at"]


@pytest.mark.chat
def test_a_second_folder_is_refused_while_the_first_is_there(staying: Any, fixture_demo: Any) -> None:
    """One machine holds the demo once. Run in another folder while the first copy is there, the
    look writes nothing, names the folder the demo is in, and exits 1."""
    looker = staying()
    first = laid_and_stopped(looker)
    other = looker.tmp / "another"
    other.mkdir()
    done = looker.run("--demo", cwd=other, env=env_of(looker))
    assert done.code == 1, done.text[-1500:]
    lines = [line.strip() for line in done.out.splitlines() if line.strip()]
    assert look().ELSEWHERE in lines, lines
    assert any(str(first.cwd / system_of(fixture_demo)) in line for line in lines), lines
    assert os.listdir(other) == [], "the refused look wrote in the second folder"
    assert s.RUN_IT not in done.out and look().STAYS not in lines
    assert looker.sweeps(dry=False) == [] and not [line for line in lines if kd.HEADING.match(line)], "a step was printed for a demo that was refused"


@pytest.mark.chat
def test_a_folder_with_edits_that_are_not_the_demos_is_refused(staying: Any, fixture_demo: Any) -> None:
    """A demo folder whose tree is neither of the demo's two versions has no recorded replies:
    the look says so, names the folder, says how to start again, and starts nothing."""
    looker = staying()
    first = laid_and_stopped(looker)
    folder = first.cwd / system_of(fixture_demo)
    changed = folder / fixture_demo.manifest["change"]["file"]
    changed.write_text(changed.read_text(encoding="utf-8") + "\nan edit of the person's own\n", encoding="utf-8")
    done = looker.run("--demo", cwd=first.cwd, env=env_of(looker))
    assert done.code == 1, done.text[-1500:]
    lines = [line.strip() for line in done.out.splitlines()]
    assert look().NOT_THE_DEMOS in lines, done.out
    assert any(folder.name in line and line != look().NOT_THE_DEMOS for line in lines), "the refusal does not name the folder"
    assert s.RUN_IT not in done.out and looker.sweeps(dry=False) == []


@pytest.mark.chat
@pytest.mark.parametrize("stdin", [None, "y\ny\n"], ids=["nobody", "y-piped-twice"])
def test_with_input_not_a_terminal_the_demo_runs_through_and_names_the_address_and_poisson_up(
        staying: Any, fixture_demo: Any, stdin: str | None) -> None:
    """With standard input not a terminal the look runs the same six steps to the verdict,
    whatever was piped in and reading none of it. It opens no browser: its closing gives the
    address of the change's page to open, and names `poisson up`. The folder stays, and the
    server it started goes on serving."""
    looker = staying()
    cwd = looker.tmp / "projects"
    cwd.mkdir()
    done = looker.run("--demo", cwd=cwd, stdin=stdin, env=env_of(looker))
    assert done.code == 0, done.text[-1500:]
    shown = kd.Shown(done.out)
    assert sorted(shown.steps) == [1, 2, 3, 4, 5, 6], shown.headings
    assert s.RUN_IT not in done.out and "types y at a terminal" not in done.out, done.out[-1500:]
    closing = " ".join(" ".join(shown.closing).split())
    assert shown.address()[1:3] == (looker.port, system_of(fixture_demo))
    assert kd.OPEN_IT in closing and kd.OPENING_IT not in done.out and "poisson up" in closing, closing
    assert looker.opened() == [], "a browser was opened with nobody at a terminal"
    assert len(looker.sweeps(dry=False)) == 2 and looker.stdin_reads() == [], looker.stdin_reads()
    assert (cwd / system_of(fixture_demo) / ".poisson" / "lab" / "demo.json").is_file()
    assert lk.port_listens(looker.port), "the address the closing gives no longer answers"


@pytest.mark.chat
def test_where_it_must_ask_and_there_is_no_terminal_the_sentence_names_poisson_demo(staying: Any, fixture_demo: Any) -> None:
    """Where a plan is not the demo's free replay (here the plan the command reads is given an
    estimate above $0) the command still asks before a run, and with no terminal there is nobody
    to ask: it prints the plan and the sentence that names the command to run at a terminal,
    `poisson demo`, and starts nothing whatever was piped in. The folder laid down stays."""
    looker = staying()
    cwd = looker.tmp / "projects"
    cwd.mkdir()
    alter = looker.control / "alter.json"
    alter.write_text(json.dumps([{"on": kd.PLAN_MADE_AT, "set": {"estimate_usd": "0.42"}}]), encoding="utf-8")
    done = looker.run("--demo", cwd=cwd, stdin="y\ny\n", env=env_of(looker, KD_LOOK_ALTER=str(alter)))
    assert done.code == 0, done.text[-1500:]
    lines = [line.strip() for line in done.out.splitlines() if line.strip()]
    assert s.NEEDS_A_TERMINAL in lines and lk.PLAN_MADE in lines, done.out[-1500:]
    assert lines.index(lk.PLAN_MADE) < lines.index(s.NEEDS_A_TERMINAL)
    assert "Run poisson demo in your own terminal." in s.NEEDS_A_TERMINAL and "look --demo" not in s.NEEDS_A_TERMINAL
    assert looker.sweeps(dry=False) == [] and looker.stdin_reads() == [], "a run was started with nobody at a terminal"
    assert (cwd / system_of(fixture_demo) / ".poisson" / "lab" / "demo.json").is_file()
    assert look().STAYS in lines and s.REMOVED not in lines


@pytest.mark.chat
def test_stopped_in_mid_run_the_folder_stays_and_nothing_is_left_running(staying: Any, fixture_demo: Any) -> None:
    """Ctrl-C while the baseline runs ends the command with 130 and the run with it. The folder
    stays and is said to, no verdict is printed, and no process or port of the run is left."""
    looker = staying()
    demo = stopped_in(looker, 1)
    assert (demo.cwd / system_of(fixture_demo)).is_dir() and look().STAYS in demo.lines()
    assert looker.printed("diff") == [] and "WORSE" not in demo.text
    assert nothing_runs(looker, demo.temp) == []
    assert not [line for line in s.processes_under(str(looker.tmp)) if "prove" in line], "the stopped run's Prove still runs"


# ================================================================ on a server that is already up

def up(looker: Any, port: int) -> dict[str, str]:
    env = looker.env(netoff=True, **{lab_ports.TEST_PORT_VARIABLE: str(port)})
    done = subprocess.run([sys.executable, "-m", "poisson_labs", "up"], env=env, cwd=str(looker.tmp), capture_output=True, text=True,
                          timeout=90, check=False)
    assert done.returncode == 0 and lk.port_listens(port), done.stdout + done.stderr
    return env


@pytest.mark.chat
def test_on_a_server_that_is_already_up_the_demo_runs_there_and_the_server_goes_on(staying: Any, fixture_demo: Any) -> None:
    """With `poisson up` already serving the lab's home, the look runs the demo on that server
    and leaves it serving when it ends."""
    looker = staying()
    env = up(looker, looker.port)
    demo = run_through(looker, env=env)
    shown = demo.shown()
    assert "WORSE" in shown.flat(6) and kd.STILL_UP in " ".join(" ".join(shown.closing).split())
    assert {int(r["port"]) for r in looker.requests() if r.get("look")} == {looker.port}, "the look did not use the server that was up"
    assert lk.port_listens(looker.port), "the look stopped a server it did not start"
    assert len(replays(looker)) == 2


@pytest.mark.chat
def test_on_a_server_that_is_already_up_ctrl_c_stops_the_run_and_not_the_server(staying: Any, fixture_demo: Any) -> None:
    """Ctrl-C in mid-run on a server the look did not start stops that run by name: its Prove
    ends, the server goes on serving, and the exit is 130."""
    looker = staying()
    env = up(looker, looker.port)
    stopped_in(looker, 1, env=env)
    s.until(lambda: not any(lk.alive(p) for p in looker.pids()), 8)       # left alone, the slowed run lasts some twenty seconds
    assert not [p for p in looker.pids() if lk.alive(p)], "the run went on after Ctrl-C"
    assert lk.port_listens(looker.port), "the look stopped a server it did not start"
    assert looker.printed("diff") == []


# ================================================================ what it says, by how the lab was run

def cached_python(tmp: Path) -> tuple[str, dict[str, str]]:
    """A Python whose environment sits where uvx keeps the one it makes for a single command
    (`<cache>/archive-v0/<name>`), with this test environment's packages on its import path."""
    prefix = tmp / "uv-cache" / "archive-v0" / "kd0000000000"
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(prefix)], check=True, capture_output=True, timeout=120)
    return str(prefix / "bin" / "python"), {"KD_SITE": sysconfig.get_paths()["purelib"]}


def test_an_environment_in_uvs_cache_is_told_from_an_installed_one(tmp_path: Path) -> None:
    """`ephemeral()` is true for an environment under uv's cache archive, and false for a
    virtual environment, a tool environment (which holds uv's receipt) and a plain prefix."""
    tools = s.lab("poisson_labs._tools")
    cached = tmp_path / "cache" / "archive-v0" / "abc"
    tool = tmp_path / "tools" / "poisson-labs"
    receipt = tmp_path / "cache2" / "archive-v0" / "tool"
    for folder in (cached, tool, receipt, tmp_path / "project" / ".venv"):
        folder.mkdir(parents=True)
    (tool / "uv-receipt.toml").write_text("", encoding="utf-8")
    (receipt / "uv-receipt.toml").write_text("", encoding="utf-8")
    assert tools.ephemeral(str(cached)) is True
    assert tools.ephemeral(str(tool)) is False and tools.ephemeral(str(receipt)) is False
    assert tools.ephemeral(str(tmp_path / "project" / ".venv")) is False
    assert tools.ephemeral() is False, "the test's own environment is an installed one"


def test_an_installed_lab_is_not_told_to_install_itself() -> None:
    """The hand-off of a lab run through uvx is the text a coding agent quotes, with the install
    line. An installed lab prints the same text without it, and still names `poisson init`. The
    ending of a demo that stays follows the same rule."""
    whole, installed = look()._handoff(installed=False), look()._handoff(installed=True)
    assert whole == lk.prompt_handoff() and PIP_INSTALL in whole
    assert PIP_INSTALL not in installed and "install Poisson Labs" not in installed and "    poisson init\n" in installed
    assert [line for line in whole.splitlines() if line not in installed.splitlines()] == [
        "To measure your own agent, install Poisson Labs and set it up:", "    " + PIP_INSTALL]
    folder = Path("/somewhere/with a space/airline-support")
    stays, through_uvx = look()._stays(folder, installed=True), look()._stays(folder, installed=False)
    assert PIP_INSTALL not in stays and "    " + PIP_INSTALL in through_uvx.splitlines()
    for text in (stays, through_uvx):
        assert "    cd '/somewhere/with a space/airline-support'" in text.splitlines()
        assert "    " + UP in text.splitlines() and "    " + INSTALL_FOR_AN_AGENT in text.splitlines()
        assert "read-only" not in text, "a demo that stays wrote a folder: its ending does not say read-only"


@pytest.mark.chat
def test_run_from_uvs_cache_the_ending_names_the_install_line_and_installed_it_leaves_it_out(
        staying: Any, fixture_demo: Any, tmp_path: Path) -> None:
    """The same demo with nobody at a terminal, run by a Python in uv's cache and by an installed
    one. As a throwaway (`--demo --work`) the first ends with the hand-off as the prompt quotes
    it, the second with the installed lab's, which has no install line. As a demo that stays,
    the closing follows the same rule: run through uvx it names the install line before
    `poisson look` and `poisson init`; an installed lab's closing has no install line. With
    nobody at a terminal neither waits: both exit."""
    looker = staying()
    cwd = looker.tmp / "elsewhere"
    cwd.mkdir()
    python, more = cached_python(tmp_path)
    env = env_of(looker)
    env["PYTHONPATH"] = os.pathsep.join([env["PYTHONPATH"], more["KD_SITE"]])
    through_uvx = subprocess.run([python, "-m", "poisson_labs", "look", "--demo", "--work", str(looker.tmp / "work-a")], cwd=str(cwd),
                                 env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=180, check=False)
    assert through_uvx.returncode == 0, through_uvx.stdout + through_uvx.stderr
    assert through_uvx.stdout.endswith(lk.prompt_handoff()), through_uvx.stdout[-700:]
    installed = looker.run("--demo", "--work", str(looker.tmp / "work-b"), cwd=cwd, env=env_of(looker))
    assert installed.code == 0, installed.text[-1500:]
    assert installed.out.endswith(lk.handoff()) and PIP_INSTALL not in installed.out, installed.out[-700:]
    assert "    poisson init" in installed.out.splitlines()
    kept = subprocess.run([python, "-m", "poisson_labs", "demo"], cwd=str(cwd), env=env, stdin=subprocess.DEVNULL, capture_output=True,
                          text=True, timeout=240, check=False)
    assert kept.returncode == 0, kept.stdout + kept.stderr
    closing = kd.Shown(kept.stdout).closing
    said = " ".join(" ".join(closing).split())
    assert closing and PIP_INSTALL in said and said.index(PIP_INSTALL) < said.index("poisson init"), kept.stdout[-1200:]
    assert "poisson look" in said and kd.FOREGROUND not in kept.stdout, kept.stdout[-1200:]
    shutil.rmtree(cwd / system_of(fixture_demo))
    kept = looker.run("--demo", cwd=cwd, env=env_of(looker))
    assert kept.code == 0, kept.text[-1500:]
    said = " ".join(" ".join(kd.Shown(kept.out).closing).split())
    assert PIP_INSTALL not in kept.out and "poisson look" in said and "poisson init" in said, kept.out[-1200:]


# ================================================================ the help

def helped(*words: str) -> str:
    done = subprocess.run([sys.executable, "-m", "poisson_labs", *words, "--help"], capture_output=True, text=True, timeout=60, check=False,
                          env={**os.environ, "PYTHONPATH": s.lab_src()})
    assert done.returncode == 0, done.stderr
    return done.stdout


def test_the_demos_help_says_the_demos_folder_stays() -> None:
    """`poisson demo --help` says what the command does: the demo's folder stays and is the
    person's to delete, `--work` makes it a throwaway, and `--no-open` opens no browser.
    `poisson look --help` says its `--demo` is `poisson demo`, and still says the same of the
    folder. `poisson --help` has a row for `demo`, and its row for `look --demo` says only that
    it is the same."""
    for text in (helped("demo"), helped("look")):
        flat = " ".join(text.split())
        assert "The folder stays" in flat and "delete it when you are done with it" in flat, text
        assert "throwaway" in flat and "--no-open" in flat and "--work FOLDER" in flat, text
    assert "poisson demo" in helped("look")
    top = helped()
    rows = [" ".join(line.split()) for line in top.splitlines()]
    assert "look --demo the same as poisson demo." in rows, top
    assert any(row.startswith("demo ") for row in rows) and "poisson demo [--work FOLDER] [--no-open]" in rows, top
