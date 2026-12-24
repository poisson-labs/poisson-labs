"""With the local server stopped, a command the lab prints says what to do first.

Every command the demo's closing screen names, and each one its answers and its change's page
lead to, says to run `poisson up`, and none is called missing from this version. A command that
starts the server itself says the same when it could not.
"""

from __future__ import annotations

import json
import subprocess
import sys
from typing import Any

import pytest
from test_kd_look_stays import env_of, lookers, run_through, staying, stopped_in, system_of  # noqa: F401 - `lookers` and `staying` are fixtures

STOPPED = "run poisson up"


@pytest.mark.parametrize("line", [["pin", "verify", "airline-support-pin-1"], ["results", "preview", "airline-support-compare-1"]])
def test_a_command_that_could_not_reach_the_server_says_to_start_it(monkeypatch: Any, capsys: Any, line: list[str]) -> None:
    """No server is up and none could be started, as when its port is another program's."""
    from poisson_labs import cli
    from poisson_labs.server import client

    monkeypatch.setattr(client, "started", lambda *a, **k: None)
    assert cli.main(line) == 1
    out = capsys.readouterr()
    assert STOPPED in (out.out + out.err).lower(), out


@pytest.mark.chat
def test_with_the_server_stopped_each_command_the_demo_names_says_to_start_it(staying: Any, fixture_demo: Any) -> None:  # noqa: F811
    """Typed into `poisson` in the demo's folder: the ones on the closing screen, and the ones
    their own answers and the change's page lead to."""
    looker = staying()
    first = run_through(looker)
    system = system_of(fixture_demo)
    env = env_of(looker)
    down = subprocess.run([sys.executable, "-m", "poisson_labs", "down"], cwd=first.cwd, env=env, capture_output=True, text=True, timeout=60)
    assert down.returncode == 0, down.stdout + down.stderr
    named = ["/stats", "/stats 1", "/verdict", "/verdict 1", "/where", "/where on_time_complaint", "/plan compare", "/plan baseline",
             f"/plan pin {system}-compare-1 --scenario on_time_complaint --seed 7", "/pins", "/fixcheck", "/keys", "/setup"]
    for command in named:
        done = subprocess.run([sys.executable, "-m", "poisson_labs"], cwd=first.cwd / system, env=env, input=command + "\n",
                              capture_output=True, text=True, timeout=60)
        said = " ".join((done.stdout + done.stderr).split()).lower()
        assert STOPPED in said and "in this version" not in said, (command, json.dumps(said[-600:]))
