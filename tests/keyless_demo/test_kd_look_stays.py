"""The demo that stays: `poisson look --demo` with no `--work`.

Run with no work folder, the demo is laid down in a folder of its own inside the folder the
command runs in, registered with the lab on this machine, and left there with its runs, so that
`poisson up`, the dashboard and a coding agent have a system to act on. The command says where the
folder is and that deleting it removes it. With `--work` the demo is the throwaway
`test_kd_look_demo.py` holds.

Each test runs the look at a pseudo-terminal on a machine made up for it (`kd_look.Looker`): the
fixture demo installed, this folder's stand-in Prove, the network made to raise and no key
variable set. Nothing is called and nothing is spent.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import sysconfig
import time
from pathlib import Path
from typing import Any

import pytest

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


class Kept:
    """One `poisson look --demo` at a terminal, with no work folder, in a folder of the person's."""

    def __init__(self, looker: Any, *, cwd: Path | None = None, env: dict | None = None) -> None:
        self.looker = looker
        self.cwd = cwd or looker.tmp / "projects"
        self.cwd.mkdir(exist_ok=True)
        self.temp = sorted(os.listdir(looker.temp))
        self.term = looker.terminal("--demo", cwd=self.cwd, env=env or looker.env(netoff=True))
        self.at = 0

    def question(self, seconds: float = 120.0) -> None:
        assert self.term.until(s.RUN_IT, seconds, after=self.at), f"no question:\n{self.term.text[-2500:]}"

    def answer(self, typed: str) -> None:
        self.at = self.term.type(typed)

    def end(self, seconds: float = 180.0) -> int | None:
        return self.term.end(seconds)

    @property
    def text(self) -> str:
        return self.term.text

    def lines(self) -> list[str]:
        return [line.strip() for line in self.text.splitlines() if line.strip()]


def system_of(fixture_demo: Any) -> str:
    return str(fixture_demo.manifest["system"])


def lab_home(looker: Any) -> Path:
    return looker.home / ".poisson" / "lab"


def replays(looker: Any) -> list[dict]:
    return [s.read_json(p) for p in sorted((lab_home(looker) / "jobs").glob("*/replay.json"))]


def nothing_runs(looker: Any, before_temp: list[str]) -> list[str]:
    """What a look that keeps its demo may not leave: a process, a listening port of its own, or
    anything in the temporary folder."""
    wrong = [f"the temporary folder holds {name}" for name in sorted(os.listdir(looker.temp)) if name not in before_temp]
    deadline = time.monotonic() + 3.0
    while any(lk.alive(p) for p in looker.pids()) and time.monotonic() < deadline:
        time.sleep(0.1)
    wrong += [f"a process the look started still runs: {p}" for p in looker.pids() if lk.alive(p)]
    wrong += [f"a process still names the test's folder: {line}" for line in s.processes_under(str(looker.tmp))]
    ports = sorted({int(r["port"]) for r in looker.requests() if r.get("host") in ("127.0.0.1", "localhost", "::1")})
    wrong += [f"a port the look used still listens: {p}" for p in ports if lk.port_listens(p)]
    return wrong


def under_way(looker: Any, demo: Kept) -> bool:
    """Whether the first run has reached Prove and written its first event."""
    return len(looker.sweeps(dry=False)) == 1 and any(any(root.rglob("events.jsonl")) for root in (lab_home(looker), demo.cwd))


def run_both(looker: Any, **how: Any) -> Kept:
    demo = Kept(looker, **how)
    demo.question()
    demo.answer("y")
    demo.question()
    demo.answer("y")
    assert demo.end() == 0, demo.text[-2500:]
    return demo


# ================================================================ the folder stays

@pytest.mark.chat
def test_with_no_work_folder_the_demo_stays_where_the_command_was_run(lookers: Any, fixture_demo: Any) -> None:
    """After `y` twice the demo's folder is still there, inside the folder the command ran in and
    named for the demo's system: a checkout with its demo record and the demo's one edit in its
    tree. The command prints its path, says it stays and that deleting it removes it, and names
    the next commands. It does not say a folder was removed. Nothing is left running, and the
    temporary folder holds nothing new."""
    looker = lookers(with_demo=True)
    installed = s.snapshot(fixture_demo.site)
    demo = run_both(looker)
    folder = demo.cwd / system_of(fixture_demo)
    assert folder.is_dir() and (folder / ".git").is_dir() and (folder / "poisson.toml").is_file(), os.listdir(demo.cwd)
    assert os.listdir(demo.cwd) == [folder.name], f"the look wrote more than the demo's folder: {os.listdir(demo.cwd)}"
    record = s.read_json(folder / ".poisson" / "lab" / "demo.json")
    assert record["schema"] == s.RECORD_SCHEMA and record["change_applied_at"], record
    lines = demo.lines()
    assert s.REMOVED not in lines, "a demo that stays is not said to be removed"
    assert look().STAYS in lines, lines[-14:]
    assert "delete the folder" in look().STAYS
    at = lines.index(look().STAYS)
    assert any(str(folder) in line or os.path.realpath(folder) in line for line in lines[at:]), lines[at:]
    after = lines[at:]
    assert any(line.startswith("cd ") and line.endswith(folder.name) for line in after), after
    assert UP in after and INSTALL_FOR_AN_AGENT in after and "poisson init" in after, after
    assert "worse" in lines[:at], "the verdict is printed before the ending"
    assert not list(demo.cwd.rglob("*.jsonl.gz")), "the tapes were copied"
    assert s.moved(installed, s.snapshot(fixture_demo.site)) == [], "the installed demo was written"
    assert nothing_runs(looker, demo.temp) == []


@pytest.mark.chat
def test_the_demo_that_stays_is_registered_with_the_lab_and_its_runs_are_recorded(lookers: Any, fixture_demo: Any) -> None:
    """The lab's home on this machine (`~/.poisson/lab`) holds the demo's system, pointing at the
    folder, and the two runs' jobs, each replayed with no miss. Both runs were asked of Prove
    once, and the network made to raise saw no call."""
    looker = lookers(with_demo=True)
    demo = run_both(looker)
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
def test_run_again_where_both_runs_are_recorded_it_runs_nothing_more(lookers: Any, fixture_demo: Any) -> None:
    """Run a second time in the same folder, and from inside the demo's own folder, the look
    finds the demo it laid down, says both runs are recorded, asks nothing and starts nothing."""
    looker = lookers(with_demo=True)
    first = run_both(looker)
    folder = first.cwd / system_of(fixture_demo)
    for cwd in (first.cwd, folder):
        done = looker.run("--demo", cwd=cwd, env=looker.env(netoff=True))
        assert done.code == 0, done.text[-1500:]
        lines = [line.strip() for line in done.out.splitlines() if line.strip()]
        assert look().ALREADY_RUN in lines and look().STAYS in lines, lines
        assert s.RUN_IT not in done.out
    assert len(looker.sweeps(dry=False)) == 2, "a run was started again"
    assert sorted(os.listdir(folder.parent)) == [folder.name] and not (folder / folder.name).exists()


@pytest.mark.chat
def test_n_at_the_comparison_keeps_the_baseline_and_the_next_run_goes_on_from_there(lookers: Any, fixture_demo: Any) -> None:
    """`n` at the comparison's question ends the command with the folder kept and its baseline
    recorded. Run again, the look says so and asks the comparison's question alone: one more run,
    and the verdict."""
    looker = lookers(with_demo=True)
    demo = Kept(looker)
    demo.question()
    demo.answer("y")
    demo.question()
    demo.answer("n")
    assert demo.end() == 0
    assert look().STAYS in demo.lines() and len(looker.sweeps(dry=False)) == 1
    again = Kept(looker)
    again.question()
    assert look().BASELINE_KEPT in again.lines(), again.text[-1500:]
    again.answer("y")
    assert again.end() == 0
    assert again.text.count(s.RUN_IT) == 1 and len(looker.sweeps(dry=False)) == 2
    assert "worse" in again.lines() and len(looker.printed("diff")) == 1


@pytest.mark.chat
def test_n_at_the_baseline_keeps_the_folder_and_the_next_run_starts_at_the_baseline(lookers: Any, fixture_demo: Any) -> None:
    """`n` at the first question starts nothing; the folder stays as laid down, and the next run
    asks the baseline's question again."""
    looker = lookers(with_demo=True)
    demo = Kept(looker)
    demo.question()
    demo.answer("n")
    assert demo.end() == 0
    folder = demo.cwd / system_of(fixture_demo)
    assert folder.is_dir() and looker.sweeps(dry=False) == []
    assert s.read_json(folder / ".poisson" / "lab" / "demo.json")["change_applied_at"] is None
    again = run_both(looker)
    assert again.text.count(s.RUN_IT) == 2 and "worse" in again.lines()


@pytest.mark.chat
def test_deleted_and_run_again_the_demo_starts_from_the_beginning(lookers: Any, fixture_demo: Any) -> None:
    """The demo's folder is the person's to delete. Deleted and run again, in the same folder or
    in another, the demo is laid down anew and runs whole: the baseline, the demo's one edit made
    after it, and the comparison's verdict. The runs of the deleted copy do not count as this
    copy's."""
    looker = lookers(with_demo=True)
    first = run_both(looker)
    name = system_of(fixture_demo)
    for cwd in (first.cwd, looker.tmp / "another"):
        for folder in (first.cwd / name, looker.tmp / "another" / name):
            shutil.rmtree(folder, ignore_errors=True)
        before = len(looker.sweeps(dry=False))
        again = run_both(looker, cwd=cwd)
        lines = again.lines()
        edit = s.MADE_EDIT.format(label=fixture_demo.manifest["change"]["label"], file=fixture_demo.manifest["change"]["file"])
        assert edit in lines, f"the demo's edit was not made on the copy laid again:\n{again.text[-2000:]}"
        assert "worse" in lines and look().ALREADY_RUN not in lines and look().BASELINE_KEPT not in lines
        assert len(looker.sweeps(dry=False)) == before + 2
        assert s.read_json((cwd / name) / ".poisson" / "lab" / "demo.json")["change_applied_at"]


@pytest.mark.chat
def test_a_second_folder_is_refused_while_the_first_is_there(lookers: Any, fixture_demo: Any) -> None:
    """One machine holds the demo once. Run in another folder while the first copy is there, the
    look writes nothing, names the folder the demo is in, and exits 1."""
    looker = lookers(with_demo=True)
    first = Kept(looker)
    first.question()
    first.answer("n")
    assert first.end() == 0
    other = looker.tmp / "another"
    other.mkdir()
    done = looker.run("--demo", cwd=other, env=looker.env(netoff=True))
    assert done.code == 1, done.text[-1500:]
    lines = [line.strip() for line in done.out.splitlines() if line.strip()]
    assert look().ELSEWHERE in lines, lines
    assert any(str(first.cwd / system_of(fixture_demo)) in line for line in lines), lines
    assert os.listdir(other) == [], "the refused look wrote in the second folder"
    assert s.RUN_IT not in done.out and look().STAYS not in lines


@pytest.mark.chat
def test_a_folder_with_edits_that_are_not_the_demos_is_refused(lookers: Any, fixture_demo: Any) -> None:
    """A demo folder whose tree is neither of the demo's two versions has no recorded replies:
    the look says so, says how to start again, and starts nothing."""
    looker = lookers(with_demo=True)
    first = Kept(looker)
    first.question()
    first.answer("n")
    assert first.end() == 0
    changed = first.cwd / system_of(fixture_demo) / fixture_demo.manifest["change"]["file"]
    changed.write_text(changed.read_text(encoding="utf-8") + "\nan edit of the person's own\n", encoding="utf-8")
    done = looker.run("--demo", cwd=first.cwd, env=looker.env(netoff=True))
    assert done.code == 1, done.text[-1500:]
    assert look().NOT_THE_DEMOS in [line.strip() for line in done.out.splitlines()], done.out
    assert s.RUN_IT not in done.out and looker.sweeps(dry=False) == []


@pytest.mark.chat
@pytest.mark.parametrize("stdin", [None, "y\ny\n"], ids=["nobody", "y-piped-twice"])
def test_with_input_not_a_terminal_the_sentence_names_the_command_to_run(lookers: Any, fixture_demo: Any, stdin: str | None) -> None:
    """With standard input not a terminal the look prints the baseline's plan and the sentence
    that names the command to run at a terminal, `poisson look --demo`, and starts nothing
    whatever was piped in. The folder laid down stays for that run."""
    looker = lookers(with_demo=True)
    cwd = looker.tmp / "projects"
    cwd.mkdir()
    done = looker.run("--demo", cwd=cwd, stdin=stdin, env=looker.env(netoff=True))
    assert done.code == 0, done.text[-1500:]
    lines = [line.strip() for line in done.out.splitlines() if line.strip()]
    assert look().NEEDS_A_TERMINAL in lines and lk.PLAN_MADE in lines, done.out[-1500:]
    assert "poisson look --demo" in look().NEEDS_A_TERMINAL
    assert looker.sweeps(dry=False) == [], "a run was started with nobody at a terminal"
    assert (cwd / system_of(fixture_demo)).is_dir() and look().STAYS in lines


@pytest.mark.chat
def test_stopped_in_mid_run_the_folder_stays_and_nothing_is_left_running(lookers: Any, fixture_demo: Any) -> None:
    """Ctrl-C while the baseline runs ends the command with 130 and the run with it. The folder
    stays, no verdict is printed, and no process or port of the run is left."""
    looker = lookers(with_demo=True)
    (looker.standin / "f11.json").write_text(json.dumps({"delay_ms": 4000}), encoding="utf-8")
    demo = Kept(looker)
    demo.question()
    demo.answer("y")
    lk.drain_until(demo.term, lambda: under_way(looker, demo), 90)
    demo.term.interrupt()
    assert demo.end(90) == 130, demo.text[-1200:]
    assert (demo.cwd / system_of(fixture_demo)).is_dir() and look().STAYS in demo.lines()
    assert looker.printed("diff") == [] and "worse" not in demo.lines()
    assert nothing_runs(looker, demo.temp) == []


# ================================================================ on a server that is already up

def up(looker: Any, port: int) -> dict[str, str]:
    env = looker.env(netoff=True, **{lab_ports.TEST_PORT_VARIABLE: str(port)})
    done = subprocess.run([sys.executable, "-m", "poisson_labs", "up"], env=env, cwd=str(looker.tmp), capture_output=True, text=True,
                          timeout=90, check=False)
    assert done.returncode == 0 and lk.port_listens(port), done.stdout + done.stderr
    return env


def down(looker: Any, env: dict[str, str]) -> None:
    subprocess.run([sys.executable, "-m", "poisson_labs", "down"], env=env, cwd=str(looker.tmp), capture_output=True, timeout=90, check=False)


@pytest.mark.chat
def test_on_a_server_that_is_already_up_the_demo_runs_there_and_the_server_goes_on(lookers: Any, fixture_demo: Any) -> None:
    """With `poisson up` already serving the lab's home, the look runs the demo on that server
    and leaves it serving when it ends."""
    looker = lookers(with_demo=True)
    port = lab_ports.lab_port()
    env = up(looker, port)
    try:
        demo = run_both(looker, env=env)
        assert "worse" in demo.lines() and look().STAYS in demo.lines()
        assert {int(r["port"]) for r in looker.requests() if r.get("look")} == {port}, "the look did not use the server that was up"
        assert lk.port_listens(port), "the look stopped a server it did not start"
        assert len(replays(looker)) == 2
    finally:
        down(looker, env)


@pytest.mark.chat
def test_on_a_server_that_is_already_up_ctrl_c_stops_the_run_and_not_the_server(lookers: Any, fixture_demo: Any) -> None:
    """Ctrl-C in mid-run on a server the look did not start stops that run by name: its Prove
    ends, the server goes on serving, and the exit is 130."""
    looker = lookers(with_demo=True)
    (looker.standin / "f11.json").write_text(json.dumps({"delay_ms": 4000}), encoding="utf-8")
    port = lab_ports.lab_port()
    env = up(looker, port)
    try:
        demo = Kept(looker, env=env)
        demo.question()
        demo.answer("y")
        lk.drain_until(demo.term, lambda: under_way(looker, demo), 90)
        demo.term.interrupt()
        assert demo.end(90) == 130, demo.text[-1200:]
        s.until(lambda: not any(lk.alive(p) for p in looker.pids()), 8)       # left alone, the slowed run lasts some twenty seconds
        assert not [p for p in looker.pids() if lk.alive(p)], "the run went on after Ctrl-C"
        assert lk.port_listens(port), "the look stopped a server it did not start"
        assert looker.printed("diff") == []
    finally:
        down(looker, env)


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
def test_run_from_uvs_cache_the_look_prints_the_whole_handoff_and_installed_it_leaves_the_install_line_out(
        lookers: Any, fixture_demo: Any, tmp_path: Path) -> None:
    """The same throwaway look (`--demo --work`, nobody at a terminal), run by a Python in uv's
    cache and by an installed one: the first ends with the hand-off as the prompt quotes it, the
    second with the installed lab's, which has no install line."""
    looker = lookers(with_demo=True)
    cwd = looker.tmp / "elsewhere"
    cwd.mkdir()
    python, more = cached_python(tmp_path)
    env = looker.env(netoff=True)
    env["PYTHONPATH"] = os.pathsep.join([env["PYTHONPATH"], more["KD_SITE"]])
    through_uvx = subprocess.run([python, "-m", "poisson_labs", "look", "--demo", "--work", str(looker.tmp / "work-a")], cwd=str(cwd),
                                 env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=180, check=False)
    assert through_uvx.returncode == 0, through_uvx.stdout + through_uvx.stderr
    assert through_uvx.stdout.endswith(lk.prompt_handoff()), through_uvx.stdout[-700:]
    installed = looker.run("--demo", "--work", str(looker.tmp / "work-b"), cwd=cwd, env=looker.env(netoff=True))
    assert installed.code == 0, installed.text[-1500:]
    assert installed.out.endswith(lk.handoff()) and PIP_INSTALL not in installed.out, installed.out[-700:]
    assert "    poisson init" in installed.out.splitlines()


# ================================================================ the help

def test_the_looks_help_says_the_demos_folder_stays() -> None:
    """`poisson look --help` says what the command does: the demo's folder stays and is the
    person's to delete, and `--work` makes it a throwaway."""
    done = subprocess.run([sys.executable, "-m", "poisson_labs", "look", "--help"], capture_output=True, text=True, timeout=60, check=False,
                          env={**os.environ, "PYTHONPATH": s.lab_src()})
    assert done.returncode == 0, done.stderr
    flat = " ".join(done.stdout.split())
    assert "The folder stays" in flat and "delete it when you are done with it" in flat, done.stdout
    assert "throwaway" in flat, done.stdout
