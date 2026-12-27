"""A world for the plan tools' lanes S, P and C: the contract fixture, loaded and served in the
test's own process by the lab's own local server through its loader
(`tests/f0_server/f0_support.py`'s `Lab`), and the lab's clients as child processes pointed at
it: `poisson mcp` with the tests' scripted MCP client, the chat in script mode, and
`poisson approve` at a pseudo-terminal. The dashboard is not drawn here: its side is what the
server answers the `dashboard` client.

Nothing is stood in but Prove, Trace and the change library, which the loader stands in. Prove's
documents are laid by the tests from `f6p_backend.py`'s (Prove at `00daf79`): the dry run's
`sweep/1` through the loader's own `sweep` switch, and `diff/1` as the stand-in's default
document. No model is called and nothing leaves loopback.
"""

from __future__ import annotations

import json
import os
import pty
import re
import select
import signal
import site
import subprocess
import sys
import time
import types
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

import f0_support
import f6p_backend as b
import f6p_support as s
from f0_support import TEST_INSTALL, q, start, wait

REPO = Path(__file__).resolve().parents[2]
F4 = REPO / "tests" / "f4_chat"
RUN_IT = "Run it? [y/N]"
SCRIPT_MODE = "a run starts only on a y typed at a terminal."
QUESTION = re.compile(r"\? \[[^\]]*\] ?$|\[y/N\] ?$|\[a/e/s/A\] ?$", re.M)

#: The loader's stand-in for the model behind a sweep: every conversation resolves, at once.
FAST = {"default": {"outcome": "resolved", "cost_usd": "0.04", "delay_ms": 0, "failure": None}, "scenarios": {},
        "per_scenario_outcomes": {}}


def slow(ms: int) -> dict[str, Any]:
    return {**FAST, "default": {**FAST["default"], "delay_ms": ms}}


def dry_run(*, cells: int = 8, replicates: int = 3, total: str | None = "0.96", mde: str | None = "0.28120", paired: bool = True) -> str:
    """Prove's dry-run `sweep/1`, as the loader's stand-in prints it for every plan."""
    return json.dumps(json.loads(b.dumps(b.sweep(rollouts=cells * replicates, cells=cells, replicates=replicates, total=total, mde=mde,
                                                 paired=paired))), indent=2) + "\n"


def envelope(scenarios: Mapping[str, str], *, whole: bool = True) -> Callable[[Path], None]:
    """Rewrites the fixture's downstream answer for the working tree: each scenario's outcome
    (`reached`, `not_seen`, `unknown`), and whether the answer is the whole answer. The fixture's
    own is not: one declared repo is not a checkout, so it was not looked at. For a
    whole answer every declared repo was looked at and every changed path was placed. Each
    scenario with runs has 39: from 2026-11-03 to 2026-11-15 where it was not seen, and from
    2026-11-01 to 2026-11-20 where it is reached."""

    def mutate(folder: Path) -> None:
        manifest = json.loads((folder / "fixture.json").read_text(encoding="utf-8"))
        case = next(c for c in manifest["upstream"]["cases"] if c["case"] == "working_tree")
        file = folder / case["envelope"]
        doc = json.loads(file.read_text(encoding="utf-8"))
        rows, held = [], []
        for name, outcome in scenarios.items():
            runs = None if outcome == "unknown" else 39
            # A reached scenario's runs begin before those of one not seen, and end after them.
            since, last = ("2026-11-01T12:00:00Z", "2026-11-20T11:00:00Z") if outcome == "reached" else \
                ("2026-11-03T12:00:00Z", "2026-11-15T11:00:00Z")
            rows.append({"scenario": name, "outcome": outcome, "reason": "no_runs" if outcome == "unknown" else None, "runs": runs,
                         "reaching": 27 if outcome == "reached" else (0 if outcome == "not_seen" else None),
                         "last_at": None if runs is None else last, "stale": False, "per_change": []})
            if runs is not None:
                held.append({"scenario": name, "runs": runs, "since": since, "last_at": last, "reaches": [{"nodes": [], "runs": runs}]})
        doc["walk"]["scenarios"], doc["map"]["scenarios"] = rows, sorted(held, key=lambda row: row["scenario"])
        counts = doc["counts"]["scenarios"]
        counts.update(total=len(rows), reached=sum(o == "reached" for o in scenarios.values()),
                      not_seen=sum(o == "not_seen" for o in scenarios.values()), unknown=sum(o == "unknown" for o in scenarios.values()),
                      with_runs=sum(o != "unknown" for o in scenarios.values()))
        counts["unknown_by_reason"] = {**{key: 0 for key in counts["unknown_by_reason"]}, "no_runs": counts["unknown"]}
        if whole:
            for repo in doc["asked"]["repos"]:
                repo.update(looked_at=True, reason=None)
            doc["counts"]["repos"]["looked_at"] = len(doc["asked"]["repos"])
            doc["counts"]["unmatched_paths"] = doc["counts"]["unmatched_no_node"] = 0
            doc["walk"]["input"]["unmatched_paths"] = []
        file.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")

    return mutate


def never_accepted(folder: Path) -> None:
    """The fixture's setup file, registered and never accepted by a person."""
    for file in list(folder.glob("repo/*poisson/lab/registration.json")) + list(folder.glob("repo/.poisson/lab/registration.json")):
        doc = json.loads(file.read_text(encoding="utf-8"))
        doc["accepted_at"] = None
        file.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")


class Typed:
    """What a command at a pseudo-terminal printed, and how it ended."""

    def __init__(self, code: int | None, out: str) -> None:
        self.code, self.out = code, out

    @property
    def flat(self) -> str:
        return re.sub(r"\s+", " ", self.out).strip()


class Terminal:
    """A command of the lab's run at a pseudo-terminal, in plain lines (input a terminal,
    `NO_COLOR` set, `TERM=dumb`), so a question is a line and its answer is a line read from the
    terminal."""

    def __init__(self, args: Sequence[str], cwd: Path, env: Mapping[str, str]) -> None:
        self.master, slave = pty.openpty()
        self.child = subprocess.Popen([sys.executable, "-m", "poisson_labs", *args], cwd=str(cwd), env=dict(env), stdin=slave,
                                      stdout=slave, stderr=slave, start_new_session=True, close_fds=True)
        os.close(slave)
        self.out = b""

    @property
    def text(self) -> str:
        return re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", self.out.decode("utf-8", "replace")).replace("\r", "")

    def _read(self, seconds: float) -> bool:
        ready, _, _ = select.select([self.master], [], [], seconds)
        if not ready:
            return False
        try:
            data = os.read(self.master, 65536)
        except OSError:
            return False
        self.out += data
        return bool(data)

    def until(self, what: str | re.Pattern[str], seconds: float = 30.0, after: int = 0) -> bool:
        """Read until the text printed after `after` holds `what`, or the command ends."""
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            held = self.text[after:]
            if (what.search(held) if isinstance(what, re.Pattern) else what in held):
                return True
            if not self._read(0.2) and self.child.poll() is not None:
                while self._read(0.2):
                    pass
                held = self.text[after:]
                return bool(what.search(held) if isinstance(what, re.Pattern) else what in held)
        return False

    def type(self, line: str) -> int:
        """Type a line and Enter. Returns where the text stood, to read what comes after."""
        at = len(self.text)
        os.write(self.master, (line + "\n").encode("utf-8"))
        return at

    def end(self, seconds: float = 30.0) -> Typed:
        deadline = time.monotonic() + seconds
        while self.child.poll() is None and time.monotonic() < deadline:
            self._read(0.2)
        if self.child.poll() is None:
            os.killpg(self.child.pid, signal.SIGKILL)
            self.child.wait(10)
            code = None
        else:
            code = self.child.returncode
        while self._read(0.1):
            pass
        os.close(self.master)
        return Typed(code, self.text)


class World:
    def __init__(self, tmp: Path, scene: str = "base", *, mutate: Callable[[Path], None] | None = None, script: Mapping[str, Any] | None = None,
                 sweep: str | None = None, diff: Mapping[str, Any] | None = None, **options: Any) -> None:
        self.tmp = tmp
        self.lab = f0_support.Lab(tmp / "lab", scene, mutate=mutate, script=dict(script if script is not None else FAST),
                                  sweep=sweep if sweep is not None else dry_run(), **options)
        self.api, self.fx, self.folder, self.backend = self.lab.api, self.lab.fx, self.lab.folder, self.lab.backend
        self.system = self.fx.system
        self.scenarios = list(self.backend.manifest["system"]["scenarios"])
        self.home = tmp / "client-home"
        s.write_home(self.home, self.backend.address, self.backend.token, install=TEST_INSTALL)
        self.harness = tmp / "harness"
        self.harness.mkdir()
        self.box = types.SimpleNamespace(project=self.folder, harness=self.harness)
        self.lay_diff(diff if diff is not None else b.diff(scenarios=self.scenarios[:4]))

    def close(self) -> None:
        self.lab.close()

    # ---- Prove's documents

    def lay_diff(self, doc: Mapping[str, Any]) -> None:
        """What the stand-in Prove prints for the `diff` of any two runs made from now on."""
        (self.lab.tools.data / "diff_default.json").write_text(json.dumps(json.loads(b.dumps(doc)), indent=2) + "\n", encoding="utf-8")

    # ---- the server, asked by the test itself (as the `cli` client)

    def as_client(self, word: str) -> Any:
        return self.api.with_(client=word)

    def plans(self) -> list[dict]:
        return self.api.items(f"/systems/{q(self.system)}/plans")

    def jobs(self) -> list[dict]:
        return self.api.items("/jobs")

    def plan(self, name: str) -> dict:
        return self.api.get(f"/plans/{q(name)}").must_be(200).json

    def job(self, name: str) -> dict:
        return self.api.get(f"/jobs/{q(name)}").must_be(200).json

    def start(self, name: str, by: str | None = None) -> Any:
        return start(self.api, name, by)

    def wait(self, name: str, **how: Any) -> dict:
        return wait(self.api, name, **how)

    def started(self, name: str, seconds: float = 30.0) -> dict:
        """The job of a plan a client was just told to start, once the server holds it, at its end."""
        f0_support.until(lambda: self.api.get(f"/jobs/{q(name)}").status == 200, seconds)
        return self.wait(name)

    def setup(self, system: str | None = None) -> dict:
        return self.api.get(f"/systems/{q(system or self.system)}/setup").must_be(200).json

    def commands(self, tool: str = "poisson-prove") -> list[list[str]]:
        return self.lab.ran(tool)

    def sweeps(self, dry: bool = False) -> list[list[str]]:
        return [c for c in self.commands() if "sweep" in c and ("--dry-run" in c) is dry]

    def downstream(self) -> Any:
        """The downstream layer's own answer for the working tree, asked in this process, where
        the loader's stand-in for the change library answers as it answers the server."""
        import importlib
        from datetime import UTC, datetime

        f7 = importlib.import_module("poisson_labs.downstream")
        return f7.answer(project=str(self.folder), setup=None, now=datetime.now(UTC),
                         question=f7.Question(ask="working_tree", node=None, change_kind=None, files=(), since=None, base=None, head=None, repo=None))

    def pc3(self) -> tuple[str, list[str]]:
        """The rule for which scenarios a comparison simulates, worked out from the downstream
        layer's answer for the working tree: `all` when the answer is not whole, else `those` (the
        scenarios reached or unknown) or `none`, and the scenarios it simulates."""
        found = self.downstream()
        assert type(found).__name__ == "Answered", f"F7 refused the working tree: {found}"
        if not found.words.whole:
            return "all", list(self.scenarios)
        rows = [dict(item) for item in found.lists.scenarios.items]
        assert found.lists.scenarios.left_out == 0
        those = [row["scenario"] for row in rows if row["outcome"] in ("reached", "unknown")]
        return ("those" if those else "none"), those

    # ---- the clients, as child processes

    def environ(self, extra: Mapping[str, str] | None = None) -> dict[str, str]:
        env = self.backend.environment()
        env["POISSON_LAB_HOME"] = str(self.home)
        env["HOME"] = str(self.tmp / "user-home")
        (self.tmp / "user-home").mkdir(exist_ok=True)
        env.update(extra or {})
        return env

    def mcp(self, *calls: tuple[str, Mapping[str, Any]], cwd: Path | None = None, **how: Any) -> list[Any]:
        """Call tools of `poisson mcp`, started in the system's folder, in one session."""
        box = self.box if cwd is None else types.SimpleNamespace(project=cwd, harness=self.harness)
        return s.ask(box, self.environ(how.pop("env", None)), *calls, **how)

    def mcp_session(self, talk: Any, **how: Any) -> Any:
        return s.serve(self.box, self.environ(how.pop("env", None)), talk, **how)

    def _chat_environ(self, extra: Mapping[str, str] | None = None) -> dict[str, str]:
        """The chat's own machine: a state folder that has seen a first run, no model, and F4's
        own site folder, whose stand-in for model access answers that there is no model."""
        state = self.tmp / "chat-state" / "poisson-labs"
        state.mkdir(parents=True, exist_ok=True)
        (state / "first-run").write_text(json.dumps({"schema": "poisson.chat.first_run/1", "at": "2026-11-20T10:00:00Z",
                                                     "version": "0.1.0a1"}) + "\n", encoding="utf-8")
        env = self.environ()
        sites = list(site.getsitepackages()) + ([site.getusersitepackages()] if site.ENABLE_USER_SITE else [])
        env.update({"PYTHONPATH": str(F4 / "f4_site") + os.pathsep + env["PYTHONPATH"], "F4_HARNESS": "1",
                    "F4_SITES": os.pathsep.join(sites), "F4_MODEL": str(F4 / "f4_model.py"),
                    "F4_MODEL_LOG": str(self.harness / "model.jsonl"), "XDG_STATE_HOME": str(self.tmp / "chat-state"), "TERM": "dumb",
                    "NO_COLOR": "1", "PYTHONUTF8": "1", "BROWSER": "true"})
        env.update(extra or {})
        return env

    def chat(self, *lines: str, env: Mapping[str, str] | None = None) -> Typed:
        """The chat in script mode: `poisson` in the system's folder, these lines on a pipe."""
        done = subprocess.run([sys.executable, "-m", "poisson_labs"], cwd=str(self.folder), env=self._chat_environ(env),
                              input="".join(line + "\n" for line in lines).encode("utf-8"), capture_output=True, timeout=180)
        return Typed(done.returncode, done.stdout.decode("utf-8", "replace") + done.stderr.decode("utf-8", "replace"))

    def command(self, *args: str, input: str | None = None, env: Mapping[str, str] | None = None) -> Typed:
        """A command of `poisson` with its input on a pipe: not a terminal."""
        done = subprocess.run([sys.executable, "-m", "poisson_labs", *args], cwd=str(self.folder), env=self._chat_environ(env),
                              input=(input or "").encode("utf-8"), capture_output=True, timeout=120)
        return Typed(done.returncode, done.stdout.decode("utf-8", "replace") + done.stderr.decode("utf-8", "replace"))

    def terminal(self, *args: str, env: Mapping[str, str] | None = None) -> Terminal:
        """A command of `poisson` at a pseudo-terminal, in plain lines."""
        return Terminal(args, self.folder, self._chat_environ(env))

    # ---- running a comparison to its end, as a person at the `cli` client would

    def compared(self, **body: Any) -> tuple[dict, dict]:
        made = self.api.post(f"/systems/{q(self.system)}/plans", {"kind": "compare", "scenarios": self.scenarios[:4], **body}).must_be(201).json
        assert made["ready"] is True, f"the plan is not ready: {made['not_ready']}"
        job = self.wait(self.start(made["name"]).must_be(202).json["name"])
        return made, job
