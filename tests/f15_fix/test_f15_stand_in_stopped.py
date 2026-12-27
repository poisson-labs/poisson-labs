"""The shared stand-in Prove (`tests/action_loop/prove_cli.py`) writes its line for every sweep that
began, whenever a stop comes.

The lab stops a job by interrupting its Prove, at whatever moment that falls, and the tests read
what ran from the line the fixture writes as the sweep ends. A stop that landed after the last
conversation once ended the stand-in with nothing written, so on a slow machine a sweep that had
run was not there to read. Here the stop is sent from the moment itself, so no test waits for it.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

STAND_IN = Path(__file__).resolve().parents[1] / "action_loop" / "prove_cli.py"
#: A fixture of one scenario and two conversations. It sends its own process the stops MOMENTS
#: names, each at the moment it names, and writes one line at the sweep's end, as the folders' do.
FIXTURE = '''
import json, os, signal
from decimal import Decimal
from pathlib import Path

MOMENTS = json.loads(os.environ["MOMENTS"])

def here(moment):
    if moment in MOMENTS:
        os.kill(os.getpid(), getattr(signal, MOMENTS.pop(moment)))

def nothing(*_):
    return None

def of_a_run(*_):
    return {}

replicates = lambda sweep: 2
refusal = before_run = refuse_run = planned_cost = design = nothing
manifest = plan = cost = extra = of_a_run
run_label = lambda sweep: "stopped"

def conversation(sweep, k, scenario, replicate, seed):
    here(f"conversation {k}")
    return {"outcome": "resolved", "t": 1.0, "horizon": 12.0, "meta": {}, "error": None, "wall_time": 0.0, "price": Decimal(0)}

def entry(sweep):
    here("the run's entry")
    return {}

def printed(sweep, doc):
    here("the run's document")
    return json.dumps(doc) + "\\n"

def note(sweep):
    here("the line")
    with open(os.environ["LINES"], "a", encoding="utf-8") as f:
        f.write(json.dumps({"end": sweep.end, "exit": sweep.exit, "done": sweep.done}) + "\\n")
'''


def swept(folder: Path, moments: dict[str, str]) -> tuple[int, list[dict], str]:
    """One sweep stopped at each of `moments`: its exit code, the lines it wrote, and its run's status."""
    (folder / "data").mkdir()
    (folder / "data" / "scenarios.json").write_text(json.dumps(["refund-late"]), encoding="utf-8")
    (folder / "fixture.py").write_text(FIXTURE, encoding="utf-8")
    lines = folder / "lines.jsonl"
    lines.touch()
    done = subprocess.run([sys.executable, str(STAND_IN), "sweep", "--yes", "--store", str(folder / "store")], cwd=folder,
                          env={**os.environ, "POISSON_STANDIN_HOME": str(folder), "POISSON_PROVE_FIXTURE": str(folder / "fixture.py"),
                               "LINES": str(lines), "MOMENTS": json.dumps(moments)},
                          capture_output=True, text=True, timeout=60)
    entries = [json.loads(one.read_text(encoding="utf-8")) for one in (folder / "store").glob("*/entry.json")]
    assert len(entries) == 1, (done.returncode, done.stderr)
    return done.returncode, [json.loads(line) for line in lines.read_text(encoding="utf-8").splitlines()], entries[0]["status"]


@pytest.mark.parametrize("stop", ["SIGINT", "SIGTERM"])
@pytest.mark.parametrize("moment", ["the run's entry", "the run's document", "the line"])
def test_a_stop_after_the_last_conversation_leaves_the_run_whole_and_its_line_written(tmp_path: Path, moment: str, stop: str) -> None:
    assert swept(tmp_path, {moment: stop}) == (0, [{"end": "done", "exit": 0, "done": 2}], "complete")


@pytest.mark.parametrize("again", [None, "the run's entry", "the line"])
def test_a_stop_during_a_conversation_ends_the_run_and_a_second_one_changes_nothing(tmp_path: Path, again: str | None) -> None:
    moments = {"conversation 2": "SIGINT", **({again: "SIGTERM"} if again else {})}
    assert swept(tmp_path, moments) == (130, [{"end": "interrupted", "exit": 130, "done": 1}], "partial")
