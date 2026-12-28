"""A key set in a shell after the lab's server was started.

A run is started by the server, so a run is given the keys that server finds. A key a person sets in
their shell is not in a server that was started before it. `poisson up` and `poisson approve` then
start the server again from this shell, with the key; with a run going on they leave it, and say what
to do when the run ends.
"""

from __future__ import annotations

import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from f0_support import Box, Lab, answers, said, shared_support, wait
from test_f0_another_version import left_running, source_of, version


@pytest.fixture
def box(tmp_path: Path, labs: Any) -> Iterator[Box]:
    """A home with one system, and a server left running from a shell that did not have its key."""
    loaded: Lab = labs(serve=False)
    made = Box(tmp_path / "box", loaded)
    (loaded.backend.tools.data / "keychain").unlink(missing_ok=True)
    env_file = Path(loaded.backend.folder) / ".env"
    if env_file.is_file():
        kept = [line for line in env_file.read_text(encoding="utf-8").splitlines() if not line.startswith(key_of(made) + "=")]
        env_file.write_text("".join(line + "\n" for line in kept), encoding="utf-8")
    yield made
    made.close()


def key_of(box: Box) -> str:
    return str(box.lab.fx.environ_names["key"])


def started_without(box: Box) -> str:
    """Start the server from a shell with no key, and give when it started."""
    kept = box.env.pop(key_of(box))
    first = box.up()
    assert first.returncode == 0, said(first)
    box.env[key_of(box)] = kept
    before = started_at(box)
    time.sleep(1.1)             # `started_at` is to the second: a server started again says another
    return before


def started_at(box: Box) -> str:
    return str(answers(box.port).json["started_at"])


def waiting(box: Box) -> str:
    plan = shared_support.plan(box.api(), box.lab.fx, "smoke")
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "key_missing", (plan["not_ready"], plan["keys"])
    return str(plan["name"])


def read(box: Box, plan: str) -> dict[str, Any]:
    return box.api().get(f"/plans/{plan}").must_be(200).json


def test_up_starts_the_server_again_with_the_key_of_this_shell(box: Box) -> None:
    before = started_without(box)
    plan = waiting(box)
    done = box.run("up")
    assert done.returncode == 0 and done.stdout.splitlines()[0] == f"The lab's server was started again with {key_of(box)}.", said(done)
    assert f"http://127.0.0.1:{box.port}/api/v1" in done.stdout, "at the same address"
    now = started_at(box)
    assert now != before and read(box, plan)["ready"] is True
    again = box.run("up")
    assert again.stdout.splitlines()[0].startswith("local server"), said(again)
    assert started_at(box) == now, "nothing is started again for a key it has"


def test_approve_starts_it_again_too_and_shows_the_same_plan_ready(box: Box) -> None:
    started_without(box)
    plan = waiting(box)
    done = box.run("approve", plan)
    assert done.returncode == 0, said(done)
    assert done.stdout.splitlines()[0] == f"poisson approve: the lab's server was started again with {key_of(box)}.", said(done)
    assert f"plan      {plan}" in done.stdout and "not ready" not in done.stdout and "a run starts only on a y" in done.stdout, said(done)


def test_a_shell_without_the_key_leaves_the_server_and_says_where_to_put_it(box: Box) -> None:
    before = started_without(box)
    plan = waiting(box)
    del box.env[key_of(box)]
    done = box.run("approve", plan)
    assert f"Set {key_of(box)} in your shell or in this folder's .env, then run this again." in done.stdout, said(done)
    assert box.run("up").stdout.startswith("local server")
    assert started_at(box) == before


def test_with_a_run_going_on_the_server_is_left_and_the_line_says_what_to_do(box: Box) -> None:
    assert box.up().returncode == 0
    api, fx = box.api(), box.lab.fx
    shared_support.baseline_for(api, fx, "slow")
    job = shared_support.start(api, shared_support.plan(api, fx, "slow")["name"]).must_be(202).json["name"]
    # The server has the key; asked for one it lacks, with that run going on, it is left alone.
    before = started_at(box)
    time.sleep(1.1)
    box.env["ANOTHER_MODEL_KEY"] = "PLANTED-another"
    asked = ("from poisson_labs.server import client\n"
             "lab = client.with_keys(client.find('cli'), ['ANOTHER_MODEL_KEY'], tell=print)\nprint(lab.port)\n")
    done = subprocess.run([sys.executable, "-c", asked], env=box.env, cwd=box.cwd, capture_output=True, text=True, timeout=60)
    assert done.stdout.splitlines() == ["the lab's server started before ANOTHER_MODEL_KEY was set and a run is going on. "
                                        "when the run ends: poisson down, then poisson up.", str(box.port)], said(done)
    assert started_at(box) == before and wait(api, job)["status"] == "done"
    after = subprocess.run([sys.executable, "-c", asked], env=box.env, cwd=box.cwd, capture_output=True, text=True, timeout=60)
    assert after.stdout.splitlines() == ["the lab's server was started again with ANOTHER_MODEL_KEY.", str(box.port)], said(after)
    assert started_at(box) != before


def test_up_leaves_a_later_labs_server_without_it(box: Box, tmp_path: Path) -> None:
    kept = box.env.pop(key_of(box))
    before = left_running(box, source_of(tmp_path / "other", "99.0.0"), "99.0.0")
    box.env[key_of(box)] = kept
    time.sleep(1.1)
    done = box.run("up")
    assert done.returncode == 0 and done.stdout.startswith("local server"), said(done)
    assert started_at(box) == before and version(box) == "99.0.0"


def test_no_key_is_printed_or_sent(box: Box) -> None:
    started_without(box)
    plan = waiting(box)
    value = box.env[key_of(box)]
    assert value not in said(box.run("approve", plan)) + said(box.run("up"))
