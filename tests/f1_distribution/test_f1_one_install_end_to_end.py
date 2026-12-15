"""F1.34 to F1.39: the one install on a clean machine, automated (lane E).

Each step of the one install is run as it is written, in a fresh environment of the running
Python with an empty home folder and no cache, from the index of `POISSON_LABS_INDEX`. A command
`doctor` prints is run as it is printed. Run once under each of Python 3.11, 3.12 and 3.13 (step
16). F1.40, a run of the same steps from PyPI, is made by hand.
"""

from __future__ import annotations

import json
import sys
import os
import pty
import re
import select
import signal
import subprocess
import time
from pathlib import Path
from typing import Any

import pytest
from packaging.version import Version

import f1_one_install as s5
import f1_support as s
from f1_support import Env, Lab, Ran

NOT_READY = "not ready"
NO_SETUP = "no poisson.toml here"
FOUR = ("prove", "trace", "tasks", "break")
BARRED = str(s.CHILDREN / "f1_no_network")
#: Tasks on a fresh install: its tokenizer is fetched by its own command and by no install.
NOT_FETCHED = ("its tokenizer is not fetched yet. only poisson tasks needs it: the demo, the dashboard and your coding agent's tools run without it. "
               "run: poisson tasks doctor --fix --yes")


def clean(table: dict[str, Any], name: str) -> str:
    """A tool's line when nothing is wrong with it: its version and no state, but for Tasks."""
    return f"{table[name]} · {NOT_FETCHED}" if name == s5.TASKS else table[name]


def line_of(screen: str, label: str) -> str:
    held = [line for line in screen.splitlines() if re.match(re.escape(label) + r"\s{2,}\S", line)]
    assert len(held) == 1, f"doctor's screen has {len(held)} lines labelled {label!r}:\n{screen}"
    return held[0][len(label) :].strip()


def last(screen: str) -> str:
    return [line for line in screen.splitlines() if line.strip()][-1]


def the_command(screen: str) -> str:
    step = last(screen)
    assert step.startswith(NOT_READY) and "run: " in step, step
    return step.split("run: ", 1)[1]


class Journey:
    """The steps 1 to 11 in one environment, each step's output kept."""

    def __init__(self, lab: Lab, name: str = "journey") -> None:
        self.lab = lab
        self.folder = lab.folder(name)
        self.env = Env(self.folder / "env", s.new_home(self.folder))
        self.index = s5.index_environ(lab)
        self.empty = self.folder / "empty"
        self.empty.mkdir()
        self.kept: dict[str, Ran] = {}
        self.times: dict[str, float] = {}
        self.seen: dict[str, Any] = {}
        self._site: Path | None = None

    def environ(self) -> dict[str, str]:
        return self.env.environ(dict(self.index))

    def inside(self) -> Env:
        """The environment the packages are in."""
        return self.env

    def bar(self, on: bool) -> None:
        """Bar the network in every Python process of the environment, whatever environment
        variables it is started with: the bar is a module in the environment's own packages that
        a `.pth` file imports. So a command the lab starts with a short environment of its own
        (a tool's `--version`, say) is barred as the lab is."""
        if self._site is None:
            told = self.inside().py("-c", "import sysconfig; print(sysconfig.get_paths()['purelib'])")
            assert told.code == 0, str(told)
            self._site = Path(told.out.strip())
        module, pth = self._site / "f1_network_bar.py", self._site / "f1_network_bar.pth"
        if on:
            module.write_bytes((Path(BARRED) / "sitecustomize.py").read_bytes())
            pth.write_text("import f1_network_bar\n", encoding="utf-8")
        else:
            pth.unlink(missing_ok=True)
            module.unlink(missing_ok=True)

    def sh(self, key: str, command: str, *, cwd: Path | None = None, barred: bool = False) -> Ran:
        """One line, typed as the step writes it, with the environment's script folder first on
        PATH."""
        if barred:
            self.bar(True)
        began = time.monotonic()
        try:
            ran = s.run(["/bin/sh", "-c", command], env=self.environ(), cwd=cwd or self.empty, timeout=900)
        finally:
            if barred:
                self.bar(False)
        self.times[key] = time.monotonic() - began
        self.kept[key] = ran
        return ran

    def both(self, key: str, command: str) -> Ran:
        """A step that needs no install, run with the network allowed and then barred, in the
        state the journey is in at that step. The first is kept under `key`, the second under
        `barred-<key>`."""
        ran = self.sh(key, command)
        self.sh(f"barred-{key}", command, barred=True)
        return ran


def steps_1_to_3(lab: Lab) -> Journey:
    def make() -> Journey:
        journey = Journey(lab)
        env = journey.env
        # An empty home folder and no cache, checked before anything is installed.
        assert sorted(path.name for path in env.home.iterdir()) == ["tmp"], "the home folder is not empty at the start"
        assert env.environ().get("PIP_NO_CACHE_DIR") == "1", "pip's cache is not turned off"
        made = s.run([sys.executable, "-m", "venv", env.folder], env=env.environ(path_first=False))
        assert made.code == 0, str(made)
        journey.kept["1"] = made
        journey.sh("2", "pip install --pre poisson-labs")
        journey.sh("3", "pip check")
        return journey

    return lab.once("journey", make)


def after_step_11(lab: Lab) -> Journey:
    def make() -> Journey:
        journey = steps_1_to_3(lab)
        assert journey.kept["2"].code == 0, str(journey.kept["2"])
        # From here on every step that is not a reinstall is run twice, the second time with the
        # network barred.
        journey.seen["4"] = journey.env.versions()
        journey.both("4a", "poisson version")
        journey.both("4b", "poisson version --json")
        journey.both("5", "poisson doctor")
        for word in FOUR:
            journey.both(f"6-{word}-through", f"poisson {word} --version")
            journey.both(f"6-{word}-direct", f"poisson-{word} --version")
        journey.both("7-through", "poisson graph --version")
        journey.both("7-direct", "poisson-graph --version")
        journey.both("7-alone-through", "poisson graph")
        journey.both("7-alone-direct", "poisson-graph")
        journey.both("8a-through", "poisson trace --help")
        journey.both("8a-direct", "poisson-trace --help")
        journey.both("8b-through", "poisson break bogus")
        journey.both("8b-direct", "poisson-break bogus")
        for key, command in (("9-direct", [str(journey.env.bin / "poisson-prove")]), ("9-through", [str(journey.env.script), "prove"])):
            journey.seen[key] = on_a_terminal(journey, command)
            journey.seen[f"barred-{key}"] = on_a_terminal(journey, command, barred=True)
        journey.sh("10a", "pip uninstall -y poisson-break", barred=True)
        journey.both("10b", "poisson doctor")
        journey.both("10c", "poisson break --version")
        if journey.kept["10b"].code == 1 and "run: " in last(journey.kept["10b"].out):
            journey.sh("11a", the_command(journey.kept["10b"].out))
            journey.both("11b", "poisson doctor")
        return journey

    return lab.once("journey-11", make)


pytest_plugins = ("f1_one_install_start",)

# --- F1.34: steps 1 to 11 (and 16, by running under each Python) -------------------------------------


def test_f1_34_step_1_the_start_is_clean(lab: Lab) -> None:
    journey = steps_1_to_3(lab)
    env = journey.env
    assert env.home.parent == journey.folder and str(lab.tmp) in str(env.home), "the home folder is not this run's own"
    caches = [env.home / ".cache" / "pip", env.home / "Library" / "Caches" / "pip"]
    assert [str(path) for path in caches if path.exists() and any(path.rglob("*.whl"))] == [], "a pip cache was used"
    environ = journey.environ()
    assert environ.get("PIP_NO_CACHE_DIR") == "1" and "PIP_CACHE_DIR" not in environ, "pip's cache is not turned off"
    assert environ["UV_CACHE_DIR"].startswith(str(env.home))
    assert not [key for key in environ if key.endswith("_API_KEY") or key.endswith("_TOKEN")], "a key is set in the shell"
    assert environ["HOME"] != os.path.expanduser("~")


def test_f1_34_step_2_one_resolve_no_build_and_all_twelve_installed(lab: Lab) -> None:
    journey = steps_1_to_3(lab)
    ran = journey.kept["2"]
    assert ran.code == 0, str(ran)
    said = ran.out + ran.err
    assert "Building wheel" not in said and "Preparing metadata" not in said and "Running setup.py" not in said
    assert "Using cached" not in said, "a cache from an earlier run was used"
    held = journey.env.versions()
    assert held[s.NAME] == lab.wheel.version
    table = s5.tested(lab.wheel)
    assert {name: held.get(name) for name in s5.TWELVE} == {name: table[name] for name in s5.TWELVE}
    assert Version(held[s5.SDK]).major == 2
    assert journey.times["2"] > 0
    (journey.folder / "step-2-seconds.txt").write_text(f"{s5.running()} {journey.times['2']:.1f}\n", encoding="utf-8")


def test_f1_34_step_3_pip_check_finds_nothing_broken(lab: Lab) -> None:
    ran = steps_1_to_3(lab).kept["3"]
    assert ran.code == 0 and "No broken requirements found." in ran.out, str(ran)


def test_f1_34_step_4_version_and_every_version_with_no_null(lab: Lab) -> None:
    journey = after_step_11(lab)
    assert (journey.kept["4a"].code, journey.kept["4a"].out) == (0, f"{s.NAME} {lab.wheel.version}\n")
    document = json.loads(journey.kept["4b"].out)
    assert None not in document.values(), document
    # Against what was installed when the step ran: a later step takes Break out and puts it back.
    held = journey.seen["4"]
    for key, name in (("poisson_prove", s5.PROVE), ("poisson_trace", s5.TRACE), ("poisson_tasks", s5.TASKS),
                      ("poisson_break", s5.BREAK), ("poisson_labs_demo", s5.DEMO), ("poisson_graph", s5.UPSTREAM), ("mcp", s5.SDK)):  # fmt: skip
        assert key in document and document[key] == held[name], key


def test_f1_34_step_5_doctor_in_an_empty_folder(lab: Lab) -> None:
    journey = after_step_11(lab)
    ran = journey.kept["5"]
    assert ran.code == 0, str(ran)
    table = s5.tested(lab.wheel)
    for name in (s5.PROVE, s5.TRACE, s5.BREAK):
        assert line_of(ran.out, name) == table[name], f"{name}'s line carries a state"
    # No step fetches Tasks' tokenizer, so its line says so and carries the command. It is no
    # failure: the step is still the folder's own and the exit code is 0.
    assert line_of(ran.out, s5.TASKS) == f"{table[s5.TASKS]} · {NOT_FETCHED}"
    assert re.split(r"\s{2,}", line_of(ran.out, s5.UPSTREAM)) == [table[s5.UPSTREAM], "downstream: yes"]
    assert re.fullmatch(re.escape(table[s5.DEMO]) + r" · (\S+, )?every recorded reply present", line_of(ran.out, "the demo"))
    assert line_of(ran.out, "local server") == "stopped · poisson up"
    assert line_of(ran.out, "poisson.toml") == "not found here"
    assert last(ran.out).startswith(f"{NOT_READY}  {NO_SETUP}")
    assert ran.err == ""


@pytest.mark.parametrize("word", FOUR)
def test_f1_34_step_6_each_tools_version_is_the_same_through_poisson(lab: Lab, word: str) -> None:
    journey = after_step_11(lab)
    through, direct = journey.kept[f"6-{word}-through"], journey.kept[f"6-{word}-direct"]
    assert (through.code, through.out, through.err) == (direct.code, direct.out, direct.err)
    assert direct.code == 0 and direct.out.split()[:1] == [f"poisson-{word}"]


def test_f1_34_step_7_graphs_version_is_the_same_line_and_exit_0_from_both(lab: Lab) -> None:
    journey = after_step_11(lab)
    through, direct = journey.kept["7-through"], journey.kept["7-direct"]
    assert (through.code, through.out, through.err) == (direct.code, direct.out, direct.err)
    assert direct.code == 0, str(direct)
    assert direct.out.split()[:2] == ["poisson-graph", journey.seen["4"][s5.UPSTREAM]], direct.out
    assert len(direct.out.splitlines()) == 1


def test_f1_34_graph_alone_is_the_same_line_and_exit_code(lab: Lab) -> None:
    journey = after_step_11(lab)
    through, direct = journey.kept["7-alone-through"], journey.kept["7-alone-direct"]
    assert (through.code, through.out, through.err) == (direct.code, direct.out, direct.err)
    assert direct.out + direct.err != ""


def test_f1_34_step_8_help_and_an_unknown_verb_are_the_tools_own(lab: Lab) -> None:
    journey = after_step_11(lab)
    for key in ("8a", "8b"):
        through, direct = journey.kept[f"{key}-through"], journey.kept[f"{key}-direct"]
        assert (through.code, through.out, through.err) == (direct.code, direct.out, direct.err), key
    assert journey.kept["8a-direct"].code == 0 and "poisson-trace" in journey.kept["8a-direct"].out
    assert "poisson doctor" not in journey.kept["8a-through"].out, "the lab's help was printed for `poisson trace --help`"
    assert journey.kept["8b-direct"].code != 0


def on_a_terminal(journey: Journey, command: list[str], *, barred: bool = False) -> tuple[int, str]:
    """Run a command with a terminal on all three standard streams, press Ctrl-C once it has
    printed a line and then nothing for a second (its screen is drawn; at most ten seconds after
    it first printed), and give its exit code and what it printed. Pressed at its first line, an
    app still drawing its screen ends after a varying number of frames, so two runs of the same
    screen would differ."""
    if barred:
        journey.bar(True)
        try:
            return on_a_terminal(journey, command)
        finally:
            journey.bar(False)
    master, slave = pty.openpty()
    child = subprocess.Popen(command, cwd=journey.empty, env=journey.environ(), stdin=slave, stdout=slave, stderr=slave,
                             start_new_session=True, preexec_fn=lambda: __import__("fcntl").ioctl(0, __import__("termios").TIOCSCTTY, 0))  # fmt: skip
    os.close(slave)
    read = b""
    pressed = False
    first = last = 0.0
    until = time.monotonic() + 60
    try:
        while time.monotonic() < until:
            ready, _, _ = select.select([master], [], [], 0.2)
            if ready:
                try:
                    data = os.read(master, 65536)
                except OSError:
                    break
                if not data:
                    break
                last = time.monotonic()
                first = first or last
                read += data
            elif child.poll() is not None:
                break
            now = time.monotonic()
            if not pressed and b"\n" in read and (now - last >= 1.0 or now - first >= 10.0):
                os.write(master, b"\x03")  # Ctrl-C, typed
                pressed = True
        code = child.wait(timeout=30)
    finally:
        if child.poll() is None:
            os.kill(child.pid, signal.SIGKILL)  # this test's own process, by its id
        os.close(master)
    return code, read.decode("utf-8", "replace").replace("\r\n", "\n")


def test_f1_34_step_9_prove_alone_opens_its_own_app_and_ctrl_c_ends_it_with_proves_code(lab: Lab) -> None:
    journey = after_step_11(lab)
    direct_code, direct_said = journey.seen["9-direct"]
    code, said = journey.seen["9-through"]
    assert said.replace("^C", "") == direct_said.replace("^C", ""), "the screen is not Prove's own"
    assert code == direct_code, f"Ctrl-C ended it with {code}; Prove's own code is {direct_code}"
    assert "Traceback" not in said and "KeyboardInterrupt" not in said


def test_f1_34_step_10_with_break_removed_doctor_says_so_and_names_the_command(lab: Lab) -> None:
    journey = after_step_11(lab)
    assert journey.kept["10a"].code == 0, str(journey.kept["10a"])
    floor = next(iter(s5.plain_lines(lab.wheel)[s5.BREAK].specifier)).version
    ran = journey.kept["10b"]
    assert ran.code == 1, str(ran)
    assert line_of(ran.out, s5.BREAK) == f"not installed · poisson-labs needs {floor} or later"
    assert last(ran.out) == f'{NOT_READY}  poisson-break is needed. run: pip install "poisson-break>={floor}"'
    gone = journey.kept["10c"]
    assert (gone.code, gone.out) == (1, "")
    assert gone.err == f'poisson: break is not installed here. run: pip install "poisson-break>={floor}"\n'


def test_f1_34_step_11_the_printed_command_puts_break_back(lab: Lab) -> None:
    journey = after_step_11(lab)
    assert "11a" in journey.kept, "step 10 printed no command to run"
    assert journey.kept["11a"].code == 0, str(journey.kept["11a"])
    ran = journey.kept["11b"]
    assert ran.code == 0, str(ran)
    assert line_of(ran.out, s5.BREAK) == journey.env.versions()[s5.BREAK]


def test_f1_34_nothing_was_written_outside_the_environment_and_the_empty_folder(lab: Lab) -> None:
    journey = after_step_11(lab)
    assert list(journey.empty.iterdir()) == [], "a step wrote in the folder doctor was run in"
    left = sorted(path.name for path in journey.env.home.iterdir() if path.name not in ("tmp", "uv-cache", "Library", ".cache"))
    assert left == [], f"a step wrote in the home folder: {left}"


def test_f1_34_step_16_this_run_is_one_of_the_three_pythons(lab: Lab) -> None:
    ran = steps_1_to_3(lab).env.py("-c", "import sys; print('%d.%d' % sys.version_info[:2])")
    assert ran.out.strip() == s5.running() and s5.running() in s.PYTHONS


# --- F1.35: step 12 ---------------------------------------------------------------------------------


def step_12(lab: Lab, old: str) -> Journey:
    def make() -> Journey:
        journey = Journey(lab, "journey-12")
        made = s.run([sys.executable, "-m", "venv", journey.env.folder], env=journey.env.environ(path_first=False))
        assert made.code == 0, str(made)
        if journey.sh("2", "pip install --pre poisson-labs").code != 0:
            return journey
        journey.sh("12a", f'pip install "poisson-prove=={old}"')
        ran = journey.both("12b", "poisson doctor")
        if ran.code == 1 and "run: " in last(ran.out):
            journey.sh("12c", the_command(ran.out))
        journey.both("12d", "poisson doctor")
        return journey

    return lab.once("journey-12", make)


def test_f1_35_step_12_a_prove_older_than_the_floor(lab: Lab) -> None:
    floor = next(iter(s5.plain_lines(lab.wheel)[s5.PROVE].specifier)).version
    # The release before the floor is asked of the index itself, a folder of wheels or an index
    # address alike: the installer is told to fetch the newest Prove below the floor.
    into = lab.folder("older-prove")
    asked = lab.bare().pip("download", *s.index_args(), "--only-binary", ":all:", "--no-deps", "--dest", into, f"{s5.PROVE}<{floor}")
    older = sorted((wheel.name.split("-")[1] for wheel in into.glob("poisson_prove-*.whl")), key=Version)
    if asked.code != 0 or not older:
        pytest.skip(f"step 12 skipped: the index holds no Prove release older than the floor {floor} that installs beside the others")
    old = older[-1]
    assert Version(old) < Version(floor)
    journey = step_12(lab, old)
    assert journey.kept["2"].code == 0, str(journey.kept["2"])
    assert journey.kept["12a"].code == 0, str(journey.kept["12a"])
    ran = journey.kept["12b"]
    assert ran.code == 1
    assert line_of(ran.out, s5.PROVE) == f"{old} · poisson-labs needs {floor} or later"
    assert last(ran.out) == f'{NOT_READY}  poisson-prove {floor} or later is needed. run: pip install --upgrade "poisson-prove>={floor}"'
    assert journey.kept["12c"].code == 0, str(journey.kept["12c"])
    back = journey.kept["12d"]
    assert back.code == 0 and Version(line_of(back.out, s5.PROVE)) >= Version(floor)


# --- F1.36: step 13, on Python 3.14 --------------------------------------------------------------


def step_13(lab: Lab) -> Journey:
    def make() -> Journey:
        journey = Journey(lab, "journey-314")
        made = s.run([s5.python_3_14(), "-m", "venv", journey.env.folder], env=journey.env.environ(path_first=False))
        assert made.code == 0, str(made)
        journey.sh("13a", "pip install --pre poisson-labs")
        journey.both("13b", "poisson doctor")
        journey.both("13c", "poisson trace")
        journey.both("13d", "poisson tasks --version")
        journey.both("13e", "poisson prove --version")
        return journey

    return lab.once("journey-314", make)


def test_f1_36_step_13_on_3_14_this_release_installs_without_trace_and_tasks(lab: Lab) -> None:
    journey = step_13(lab)
    assert journey.kept["13a"].code == 0, str(journey.kept["13a"])
    held = journey.env.versions()
    assert held[s.NAME] == lab.wheel.version, "an older release was installed"
    assert s5.TRACE not in held and s5.TASKS not in held


def test_f1_36_step_13_doctor_shows_the_two_as_needing_3_11_to_3_13_and_exits_1(lab: Lab) -> None:
    journey = step_13(lab)
    ran = journey.kept["13b"]
    python = journey.env.py("-c", "import platform; print(platform.python_version())").out.strip()
    assert ran.code == 1, str(ran)
    assert line_of(ran.out, s5.TRACE) == f"not installed · Trace needs Python 3.11 to 3.13, and this is {python}"
    assert line_of(ran.out, s5.TASKS) == f"not installed · Tasks needs Python 3.11 to 3.13, and this is {python}"
    # `--pre` is in the command while the lab's own version is a pre-release.
    pre = "" if s.is_final(lab.wheel.version) else " --pre"
    assert last(ran.out) == (f"{NOT_READY}  poisson-trace and poisson-tasks need Python 3.11 to 3.13. run: python3.13 -m venv "
                             f".venv-poisson && .venv-poisson/bin/pip install{pre} poisson-labs")  # fmt: skip
    held = journey.env.versions()
    assert line_of(ran.out, s5.PROVE) == held[s5.PROVE] and line_of(ran.out, s5.BREAK) == held[s5.BREAK]


def test_f1_36_step_13_poisson_trace_gives_section_5_3s_line(lab: Lab) -> None:
    journey = step_13(lab)
    python = journey.env.py("-c", "import platform; print(platform.python_version())").out.strip()
    pre = "" if s.is_final(lab.wheel.version) else " --pre"
    for key, word in (("13c", "trace"), ("13d", "tasks")):
        ran = journey.kept[key]
        assert (ran.code, ran.out) == (1, ""), str(ran)
        assert ran.err == (f"poisson: {word} needs Python 3.11 to 3.13, and this is {python}. run: python3.13 -m venv "
                           f".venv-poisson && .venv-poisson/bin/pip install{pre} poisson-labs\n")  # fmt: skip
    assert journey.kept["13e"].code == 0, "Prove does not run on 3.14"


# --- F1.37: steps 14 and 15, as a uv tool --------------------------------------------------------------


class ToolJourney(Journey):
    def __init__(self, lab: Lab) -> None:
        super().__init__(lab, "journey-uv-tool")
        self.env = Env(self.folder / "shim", self.env.home)
        self.env.bin.mkdir(parents=True)
        self.tools = self.folder / "tools"
        self.index = {**self.index, "UV_TOOL_DIR": str(self.tools), "UV_TOOL_BIN_DIR": str(self.env.bin),
                      "UV_PYTHON": sys.executable}  # fmt: skip

    def inside(self) -> Env:
        return Env(self.tools / s.NAME, self.env.home)

    def environ(self) -> dict[str, str]:
        made = super().environ()
        made["PATH"] = f"{self.env.bin}{os.pathsep}{os.path.dirname(s.uv())}{os.pathsep}/usr/bin:/bin:/usr/sbin:/sbin"
        return made


def steps_14_and_15(lab: Lab) -> ToolJourney:
    def make() -> ToolJourney:
        journey = ToolJourney(lab)
        if journey.sh("14a", "uv tool install --prerelease allow poisson-labs").code != 0:
            return journey
        journey.both("14b", "command -v poisson && poisson doctor")
        journey.sh("15a", 'rm "$(uv tool dir)/poisson-labs/bin/poisson-tasks"')
        journey.both("15b", "poisson doctor")
        if journey.kept["15b"].code == 1 and "run: " in last(journey.kept["15b"].out):
            journey.sh("15c", the_command(journey.kept["15b"].out))
            journey.both("15d", "poisson doctor")
        return journey

    return lab.once("journey-uv-tool", make)


def test_f1_37_step_14_as_a_uv_tool_poisson_is_on_path_and_every_line_is_clean(lab: Lab) -> None:
    journey = steps_14_and_15(lab)
    assert journey.kept["14a"].code == 0, str(journey.kept["14a"])
    ran = journey.kept["14b"]
    assert ran.code == 0, str(ran)
    assert "VIRTUAL_ENV" not in journey.environ()
    assert ran.out.splitlines()[0] == str(journey.env.script)
    table = s5.tested(lab.wheel)
    # Every tool's line is clean; Tasks' says its tokenizer is not fetched, which is no failure.
    for name in (s5.PROVE, s5.TRACE, s5.TASKS, s5.BREAK):
        assert line_of(ran.out, name) == clean(table, name)
    assert last(ran.out).startswith(f"{NOT_READY}  {NO_SETUP}")


def test_f1_37_step_15_a_removed_script_is_said_and_the_fix_is_in_uv_tools_form(lab: Lab) -> None:
    journey = steps_14_and_15(lab)
    assert journey.kept["15a"].code == 0, str(journey.kept["15a"])
    ran = journey.kept["15b"]
    assert ran.code == 1, str(ran)
    version = s5.tested(lab.wheel)[s5.TASKS]
    assert line_of(ran.out, s5.TASKS) == f"{version} · its command did not start"
    pre = "" if s.is_final(lab.wheel.version) else " --prerelease allow"
    assert last(ran.out) == (f"{NOT_READY}  poisson-tasks {version} does not start. "
                             f"run: uv tool install --force --reinstall{pre} poisson-labs")  # fmt: skip


def test_f1_37_step_15_running_the_fix_puts_it_back(lab: Lab) -> None:
    journey = steps_14_and_15(lab)
    assert "15c" in journey.kept, "step 15 printed no command to run"
    assert journey.kept["15c"].code == 0, str(journey.kept["15c"])
    ran = journey.kept["15d"]
    assert ran.code == 0, str(ran)
    assert line_of(ran.out, s5.TASKS) == clean(s5.tested(lab.wheel), s5.TASKS)


# --- F1.38: with the network barred ---------------------------------------------------------------------

#: Every step after 3 that is no reinstall, by the journey it is a step of. Each was run with
#: the network allowed and then barred, in the state its journey was in at that step.
OFFLINE = {
    "the first journey": ("4a", "4b", "5", *(f"6-{word}-{way}" for word in FOUR for way in ("through", "direct")),
                          "7-through", "7-direct", "7-alone-through", "7-alone-direct", "8a-through", "8a-direct",
                          "8b-through", "8b-direct", "10b", "10c", "11b"),
    "an older Prove": ("12b", "12d"),
    "Python 3.14": ("13b", "13c", "13d", "13e"),
    "a uv tool": ("14b", "15b", "15d"),
}  # fmt: skip


def test_f1_38_the_bar_stops_a_connection() -> None:
    # The check can fail: under the bar a Python that reaches for the network is refused.
    ran = s.run([sys.executable, "-c", "import socket; socket.create_connection(('127.0.0.1', 9))"],
                env={"PATH": "/usr/bin:/bin", "PYTHONPATH": BARRED})  # fmt: skip
    assert ran.code != 0 and "bar the network" in ran.err


def test_f1_38_the_bar_holds_in_a_process_started_with_an_environment_of_its_own(lab: Lab) -> None:
    # The lab starts each tool's command with a short environment it makes itself. The bar is in
    # the environment's own packages, so such a process is barred too; and it is gone afterwards.
    journey = after_step_11(lab)
    reach = [str(journey.env.python), "-c", "import socket; socket.create_connection(('127.0.0.1', 9))"]
    short = {"PATH": "/usr/bin:/bin", "HOME": str(journey.env.home)}
    journey.bar(True)
    try:
        barred = s.run(reach, env=short)
        isolated = s.run([reach[0], "-I", *reach[1:]], env=short)
        tool = s.run([str(journey.env.bin / "poisson-prove"), "--version"], env=short)
    finally:
        journey.bar(False)
    assert barred.code != 0 and "bar the network" in barred.err
    assert isolated.code != 0 and "bar the network" in isolated.err
    assert tool.code == 0, "a tool's own version command does not run under the bar"
    after = s.run(reach, env=short)
    assert "bar the network" not in after.err, "the bar was left in the environment"


@pytest.mark.parametrize(("which", "key"), [(which, key) for which, keys in OFFLINE.items() for key in keys])
def test_f1_38_with_the_network_barred_the_step_gives_the_same_output(lab: Lab, which: str, key: str) -> None:
    if which == "an older Prove":
        test_f1_35_step_12_a_prove_older_than_the_floor(lab)  # skips, saying why, when there is no such release
        journey = step_12(lab, "")
    else:
        journey = {"the first journey": after_step_11, "Python 3.14": step_13, "a uv tool": steps_14_and_15}[which](lab)
    assert key in journey.kept and f"barred-{key}" in journey.kept, f"the journey did not reach step {key}"
    free, barred = journey.kept[key], journey.kept[f"barred-{key}"]
    assert (barred.code, barred.out, barred.err) == (free.code, free.out, free.err)
    assert "bar the network" not in barred.out + barred.err


def test_f1_38_with_the_network_barred_the_first_journey_reached_its_end(lab: Lab) -> None:
    journey = after_step_11(lab)
    assert "11b" in journey.kept and journey.kept["11b"].code == 0, "the journey did not reach its end"


def test_f1_38_with_the_network_barred_proves_own_app_opens_and_ends_the_same(lab: Lab) -> None:
    journey = after_step_11(lab)
    for way in ("direct", "through"):
        (code, said), (barred_code, barred_said) = journey.seen[f"9-{way}"], journey.seen[f"barred-9-{way}"]
        assert (barred_code, barred_said.replace("^C", "")) == (code, said.replace("^C", "")), way
        assert "bar the network" not in barred_said


def test_f1_38_with_the_network_barred_break_is_taken_out(lab: Lab) -> None:
    # Taking a package out needs no network, so the journey's own removal is run barred.
    ran = after_step_11(lab).kept["10a"]
    assert ran.code == 0 and "bar the network" not in ran.out + ran.err, str(ran)


# --- F1.39: at the release -------------------------------------------------------------------------------


@pytest.mark.waits("the release: PyPI as the index, every letter in f1_versions.json filled in, and no stand-in installed")
def test_f1_39_at_the_release_the_index_is_pypi_and_every_tool_is_a_real_release(lab: Lab) -> None:
    """F1.34 to F1.38 pass again from PyPI. This test is what says a run was that run: it fails
    while the index is a folder, while a letters file stands in for f1_versions.json, or while any
    installed tool is a stand-in made by these tests."""
    waiting = []
    given = s.setting("POISSON_LABS_INDEX") or ""
    if "://" not in given:
        waiting.append("POISSON_LABS_INDEX is a folder of wheels, not the index of the release")
    if s.setting("POISSON_LABS_LETTERS"):
        waiting.append("POISSON_LABS_LETTERS stands in for f1_versions.json")
    unruled = sorted(name for name, held in s5.letters().items() if held is None)
    if unruled:
        waiting.append(f"letters not filled in: {', '.join(unruled)}")
    stand_ins = s5.stand_ins_in(steps_1_to_3(lab).env) if steps_1_to_3(lab).kept["2"].code == 0 else []
    if stand_ins:
        waiting.append(f"stand-ins are installed in place of real releases: {', '.join(stand_ins)}")
    if waiting:
        pytest.fail("waiting on the release: " + "; ".join(waiting), pytrace=False)
