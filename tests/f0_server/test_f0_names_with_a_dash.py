"""A scenario or a failure whose name begins with a dash is a name to the tools, not an option.

The setup file takes any name. Prove and Trace read a word that begins with a dash as an option of
their own, so the lab gives an option and its value as one word, `--event=-late`. Each command here
is made by the lab's own code. It is held to name every outcome and scenario asked about, and is then read
by the real tool's own parser: over a store with no run in it, a command that is read gets as far as the
store (exit 1), and one that is not ends at once (2). Trace and Prove also read a command that leaves a
name out, so the parser alone does not say that each was asked about.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from poisson_labs.server import _calls as calls
from poisson_labs.server import _jobs as jobs
from poisson_labs.server import _tools as tools

SETUP = """[outcomes]
success = "resolved"
failure = ["-late", "--store", "lost"]
default = "lost"
"""
NAMES = ["-late", "--store", "lost"]


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    (tmp_path / "poisson.toml").write_text(SETUP, encoding="utf-8")
    (tmp_path / "prove-runs").mkdir()
    return tmp_path


def asked(module: str, args: list[str], folder: Path) -> subprocess.CompletedProcess[str]:
    pytest.importorskip(module)
    return subprocess.run([sys.executable, "-m", module, *args], cwd=folder, capture_output=True, text=True, encoding="utf-8", check=False)


def reached_the_store(done: subprocess.CompletedProcess[str]) -> bool:
    return done.returncode == 1 and "expected one argument" not in done.stderr


def given(command: list[str], option: str) -> list[str]:
    """What a command names under an option, in its order: each as one word with the option."""
    return [word.removeprefix(f"{option}=") for word in command if word.startswith(f"{option}=")]


def rows(*outcomes: str, scenario: str = "-late") -> list[dict[str, Any]]:
    return [{"outcome": outcome, "config": {"scenario": scenario}, "config_hash": "ab12", "replicate_index": n} for n, outcome in enumerate(outcomes)]


def test_prove_reads_each_failure_the_check_is_asked_about(folder: Path) -> None:
    command = tools.prove(folder, "check", "run-a", "run-b",
                          *jobs.check_events({"outcomes": {"success": "resolved", "failure": NAMES, "default": "lost"}}))
    assert given(command, "--event") == [*NAMES, "app_error", "resolved"], command
    done = asked("poisson_prove", command, folder)
    assert reached_the_store(done), (done.returncode, done.stderr)


@pytest.mark.parametrize("verb", ["where", "compare"])
def test_trace_reads_each_failure_a_run_carries(folder: Path, verb: str) -> None:
    events = calls.trace_events(folder, rows(*NAMES))
    runs = ["run-a"] if verb == "where" else ["run-a", "run-b"]
    more = ["--max-mde-hr", "1.5"] if verb == "compare" else []
    command = [verb, *runs, *events, "--json", "--by", "step", *more, "--store", tools.trace_store(folder)]
    assert given(command, "--event") == NAMES, command
    done = asked("poisson_trace", command, folder)
    assert reached_the_store(done), (done.returncode, done.stderr)


def test_trace_reads_the_scenario_one_side_is_asked_for(folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The command `where` runs for one scenario of a run that holds others."""
    ran: list[list[str]] = []

    def answered(tool: str, args: list[str], cwd: Path) -> None:
        ran.append(args)

    monkeypatch.setattr(tools, "rows", lambda *a, **k: [*rows("lost"), *rows("lost", scenario="refund")])
    monkeypatch.setattr(tools, "answered", answered)
    run = {"captured": {"steps": True}, "prove": {"run_id": "run-a"}}
    calls.where_side(None, folder, run, "-late", [], own_only=True)       # type: ignore[arg-type]
    (command,) = ran
    assert given(command, "--scenario") == ["-late"] and given(command, "--event") == ["lost"], command
    done = asked("poisson_trace", command, folder)
    assert reached_the_store(done), (done.returncode, done.stderr)


def test_the_command_as_shown_is_the_command_that_ran(folder: Path) -> None:
    said = tools.shown(tools.TRACE, ["where", "run-a", *calls.trace_events(folder, rows("-late")), "--json", "--store", tools.trace_store(folder)], folder)
    assert said == "poisson-trace where run-a --event=-late --json --store prove-runs"
