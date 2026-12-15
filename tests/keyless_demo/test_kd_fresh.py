"""The end-to-end test: a fresh machine, a sample repo, the prompt pasted (KD.50). Lane F.
Every test here waits.

A scripted stand-in for the coding agent runs the prompt's own commands,
exactly as the prompt writes them, through the real uvx from the real package index, and the
machine is compared with what it was. That cannot run before a release of `poisson-labs` that
holds `poisson look`, and the demo wheel, are on PyPI, and it must never
run on a developer's machine: it contacts the package index. So each test starts by asking the
machine whether it is one of the two fresh machines, and fails, with no call made, when it
is not told so:

    KD_FRESH_MACHINE    `linux-container` or `macos-vm`: a clean machine, a new user, an empty home
    KD_FRESH_HOSTS      a file the machine's own network record writes every host contacted to,
                        one a line (the test cannot see beyond its own processes)

Run it there four times in all: on each machine, once with a Python 3.11 to 3.13 on the path and
once with none (uv then fetches one into the temporary folder). What it files
(the download's size, the time of each step, uv's version, the hosts) goes with the run's results.

The look's own behaviour on a repo, with a stand-in uvx and the lab from this checkout, is held
today by `test_kd_look.py` and `test_kd_look_demo.py` (KD.32 to KD.49).
"""

from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

import pytest

import kd_look as lk
import kd_support as s

WAITS = ("a release of poisson-labs that holds poisson look, and the wheel poisson-labs-demo, on PyPI; "
         "and a run on two fresh machines, a clean Linux container and a clean macOS virtual machine, each telling "
         "the test so in KD_FRESH_MACHINE")
pytestmark = [pytest.mark.fresh, pytest.mark.waits(WAITS)]

PASSES = ["a Python 3.11 to 3.13 on the path", "no Python 3.11 to 3.13 on the path"]
#: The only hosts the run may contact: the package index's, and, on the pass with no
#: Python, the hosts uv fetches a Python from.
INDEX_HOSTS = ("pypi.org", "files.pythonhosted.org")
PYTHON_HOSTS = ("github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com")
TOOLS = ("sh", "git", "uvx", "uv", "mktemp", "rm", "env", "cat", "ls", "mkdir", "dirname", "basename", "uname", "tr", "sed", "id")


def fresh_machine() -> str:
    """Which of the two fresh machines this is, or a failure before anything is run."""
    s.lab(s.DEMO)
    name = os.environ.get("KD_FRESH_MACHINE", "").strip()
    assert name in ("linux-container", "macos-vm"), "this is not one of the two fresh machines (KD_FRESH_MACHINE): the test waits on " + WAITS
    assert os.environ.get("KD_FRESH_HOSTS", "").strip(), "KD_FRESH_HOSTS names no record of the hosts the machine contacted"
    for tool in ("sh", "git", "uvx"):
        assert shutil.which(tool), f"{tool} is not on this machine"
    return name


def tool_path(folder: Path, with_python: bool) -> str:
    """A `PATH` of one folder: the tools the prompt's commands need, and a Python 3.11 to 3.13
    only when the pass has one."""
    folder.mkdir(parents=True)
    for tool in TOOLS:
        found = shutil.which(tool)
        if found:
            os.symlink(found, folder / tool)
    if with_python:
        found = next((shutil.which(f"python3.{minor}") for minor in (13, 12, 11) if shutil.which(f"python3.{minor}")), None)
        assert found, "this pass needs a Python 3.11 to 3.13 on the machine"
        os.symlink(found, folder / Path(found).name)
        os.symlink(found, folder / "python3")
    return str(folder)


class Agent:
    """The scripted stand-in for the coding agent: it runs the prompt's commands as written."""

    def __init__(self, tmp: Path, sample: Any, with_python: bool) -> None:
        import kd_repo

        self.sample = sample
        self.home = sample.home                                   # the user's home: its global git settings are planted
        self.temp = Path(os.environ.get("TMPDIR") or "/tmp")
        self.elsewhere = tmp / "outside-the-repo"
        self.elsewhere.mkdir()
        self.kept = tmp / "proves-documents"
        self.kept.mkdir()
        self.env = {"PATH": tool_path(tmp / "tools", with_python), "HOME": str(self.home), "TERM": "dumb", "NO_COLOR": "1",
                    "LANG": os.environ.get("LANG", "C.UTF-8"), **kd_repo.ENVIRON_MARKERS}
        self.commands = lk.prompt_commands()
        self.times: dict[str, float] = {}

    def snapshot(self) -> dict[str, Any]:
        return {"repo": s.snapshot(self.sample.folder), "status": subprocess.run(["git", "-C", str(self.sample.folder), "status", "--porcelain=v2"],
                                                                                 capture_output=True, text=True, env={**self.env, "GIT_OPTIONAL_LOCKS": "0"}).stdout,
                "home": s.snapshot(self.home, times=False), "temp": sorted(os.listdir(self.temp)), "ports": s.listening(),
                "processes": sorted(line.split(None, 1)[1] for line in s.processes_under("poisson"))}

    def sh(self, text: str, cwd: Path, timeout: float = 1800.0) -> subprocess.CompletedProcess:
        began = time.monotonic()
        done = subprocess.run(["sh", "-c", text], cwd=str(cwd), env=self.env, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
        self.times[text.split()[0] + f"-{len(self.times)}"] = round(time.monotonic() - began, 1)
        return done

    def keep_proves_documents(self, stop: threading.Event) -> None:
        """The hook while the demo runs: a copy of Prove's documents of the demo's run, taken from
        the run's own folder before the command removes it, and of nothing else."""
        while not stop.is_set():
            for found in self.temp.glob("*/work/home/jobs/*/*.json"):
                if found.name in ("diff.json", "sweep.json"):
                    target = self.kept / f"{found.parent.name}-{found.name}"
                    try:
                        if not target.exists():
                            shutil.copy2(found, target)
                    except OSError:
                        pass
            time.sleep(0.02)


def unchanged(agent: Agent, before: dict[str, Any], sample: Any) -> None:
    """The machine after a run is as it was before: the repo, its `.git`, its status, the home
    folder, the temporary folder, the processes and the ports."""
    after = agent.snapshot()
    assert s.moved(before["repo"], after["repo"]) == [], "the repo or its .git changed"
    assert after["status"] == before["status"]
    assert s.moved(before["home"], after["home"]) == [], "the home folder changed"
    assert [name for name in after["temp"] if name not in before["temp"]] == [], "the temporary folder holds something new"
    assert after["ports"] <= before["ports"], f"a port still listens: {sorted(after['ports'] - before['ports'])}"
    assert [p for p in after["processes"] if p not in before["processes"]] == [], "a process of the run remains"
    assert sample.marks() == [], f"a hook, a filter, a monitor, a signing program or an import ran: {sample.marks()}"
    assert sample.listener.connections == 0 and sample.index.connections == 0, "a trapped module, or the repo's planted index, was contacted"


def hosts_contacted() -> list[str]:
    return sorted({line.strip() for line in Path(os.environ["KD_FRESH_HOSTS"]).read_text(encoding="utf-8").splitlines() if line.strip()})


@pytest.mark.parametrize("which", PASSES)
def test_kd_50_the_prompt_pasted_on_a_fresh_machine(tmp_path: Path, which: str, record_property: Any) -> None:
    """KD.50: the whole run. The prompt's two commands,
    run as written; the three parts on the sample repo; the demo with `y` typed twice and Prove's
    `worse`; and the repo, its `.git`, the home folder, the temporary folder, the processes and
    the ports as they were, with only the package index contacted."""
    machine = fresh_machine()
    import kd_repo

    sample = kd_repo.sample(tmp_path / "sample")
    try:
        agent = Agent(tmp_path, sample, with_python=which == PASSES[0])
        before = agent.snapshot()
        # step 0
        versions = [agent.sh(f"{tool} --version", sample.folder) for tool in ("uvx", "git")]
        assert all(done.returncode == 0 for done in versions), [done.stderr for done in versions]
        # step 1, in the repo
        looked = agent.sh(agent.commands[0], sample.folder)
        assert looked.returncode == 0, looked.stderr[-2000:]
        parts = lk.parts(looked.stdout)
        assert list(parts) == list(lk.PARTS), list(parts)
        cited = lk.citations(parts["system map"])
        assert cited and all(kd_repo.line(sample.folder, cite) is not None for cite in cited), cited
        assert lk.EDITS.split("{n}")[0] in parts["downstream of your last change"], "the answer is not for the working tree's edits"
        plan = parts["dry-run plan"]
        assert re.search(r"\d+ conversations", plan) and ("Estimated" in plan or lk.NOT_PRICED in plan)
        assert lk.NO_LIMIT in plan or "could catch a change of about" in plan
        assert "[y/N]" not in looked.stdout and s.RUN_IT not in looked.stdout, "the look asked a question"
        assert looked.stdout.endswith(lk.prompt_handoff())
        # step 2, at a pseudo-terminal, outside the repo, typing y twice
        stop = threading.Event()
        keeper = threading.Thread(target=agent.keep_proves_documents, args=(stop,), daemon=True)
        keeper.start()
        began = time.monotonic()
        term = s.Terminal(["sh", "-c", agent.commands[1]], agent.elsewhere, agent.env)
        try:
            at_last = 0
            for _ in range(2):
                assert term.until(s.RUN_IT, 1800, after=at_last), term.text[-1500:]
                at_last = term.type("y")
            assert term.until(s.REMOVED, 1800, after=at_last), term.text[-1500:]
        finally:
            code = term.end(120)
            stop.set()
            keeper.join(5)
        agent.times["demo"] = round(time.monotonic() - began, 1)
        assert code == 0, term.text[-1500:]
        words = s.lab("poisson_labs.words")
        (diff,) = [s.read_json(p) for p in sorted(agent.kept.glob("*-diff.json"))]
        said = term.text[term.text.rindex(s.RUN_IT):]
        assert diff["verdict"] == "worse" and re.search(r"(?m)^\s*worse\s*$", said), said[-1200:]
        panel = diff["by_event"][diff["events"][0]]
        assert words.limit_sentence(panel.get("max_mde_unchanged")) in re.sub(r"\s+", " ", said)
        for cell in panel["cells"]:
            if cell["verdict"] != "unchanged":
                assert f"{cell['events_a']} of {cell['n_a']}" in said and f"{cell['events_b']} of {cell['n_b']}" in said, cell
        # step 5
        unchanged(agent, before, sample)
        contacted = hosts_contacted()
        allowed = INDEX_HOSTS + (PYTHON_HOSTS if which == PASSES[1] else ())
        assert [h for h in contacted if not h.endswith(allowed)] == [], contacted
        assert not [m for m in kd_repo.ALL_MARKERS if m in looked.stdout + looked.stderr + term.text], "a planted key was printed"
        # step 7, filed
        record_property("machine", machine)
        record_property("uv", versions[0].stdout.strip())
        record_property("hosts", ", ".join(contacted))
        record_property("seconds", str(agent.times))
    finally:
        sample.close()


@pytest.mark.parametrize("step", ["the look, during its plan", "the demo, at its first question", "the demo, during the baseline"])
def test_kd_50_ctrl_c_at_each_step_leaves_the_machine_as_it_was(tmp_path: Path, step: str) -> None:
    """KD.50: Ctrl-C at each step. After the prompt's shell exits, the machine is as it was
    (`unchanged`)."""
    fresh_machine()
    import kd_repo

    sample = kd_repo.sample(tmp_path / "sample")
    try:
        agent = Agent(tmp_path, sample, with_python=True)
        before = agent.snapshot()
        demo = not step.startswith("the look")
        term = s.Terminal(["sh", "-c", agent.commands[1 if demo else 0]], agent.elsewhere if demo else sample.folder, agent.env)
        try:
            if step == "the look, during its plan":
                assert term.until("downstream of your last change", 1800), term.text[-1500:]
            else:
                assert term.until(s.RUN_IT, 1800), term.text[-1500:]
                if step.endswith("the baseline"):
                    term.type("y")
                    time.sleep(1.0)
            term.interrupt()
        finally:
            code = term.end(120)
        assert code is not None and code != 0, (code, term.text[-800:])
        unchanged(agent, before, sample)
    finally:
        sample.close()


def test_kd_50_killed_mid_plan_the_traps_folder_is_removed_when_the_shell_exits(tmp_path: Path) -> None:
    """KD.50: the look killed (SIGKILL) mid-plan. Once the prompt's shell exits, its `trap`
    has removed the temporary folder, and the machine is as it was (`unchanged`)."""
    fresh_machine()
    import kd_repo

    sample = kd_repo.sample(tmp_path / "sample")
    try:
        agent = Agent(tmp_path, sample, with_python=True)
        before = agent.snapshot()
        child = subprocess.Popen(["sh", "-c", agent.commands[0]], cwd=str(sample.folder), env=agent.env, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True, start_new_session=True)
        seen = ""
        deadline = time.monotonic() + 1800
        while "downstream of your last change" not in seen and time.monotonic() < deadline and child.poll() is None:
            seen += child.stdout.readline()
        looks = [line.split()[0] for line in s.processes_under("poisson look") if "uvx" not in line.split(None, 1)[1].split()[0]]
        assert looks, "the look's own process was not found"
        for pid in looks:
            os.kill(int(pid), signal.SIGKILL)
        child.wait(300)
        unchanged(agent, before, sample)
    finally:
        sample.close()
