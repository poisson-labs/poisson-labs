"""A call to the lab's own local server that gets no answer does not end the demo.

The command asks its server many times while a run plays. A read that got no answer is asked
again for a few seconds: it changes nothing, so it may be. A call that starts or makes something
is sent once. When the server stays silent the command says that, in a sentence with what to do,
and ends as a refusal does: never with the line for a failure nobody expected.
"""

from __future__ import annotations

import json
import time
from typing import Any

import kd_look as lk
import kd_support as s
import pytest

from poisson_labs import cli

pytestmark = pytest.mark.server

samples, lookers = lk.make_fixtures()

SILENT = "The lab's local server stopped answering, so this command stopped. Run the same command again."


def demo(looker: Any, on: str, first: int, times: int) -> Any:
    """`poisson look --demo` run to its end, with these of its calls dropped."""
    cwd = looker.tmp / "elsewhere"
    cwd.mkdir()
    drop = json.dumps({"on": on, "from": first, "times": times})
    return looker.run("--demo", "--work", str(looker.tmp / "work"), cwd=cwd, env=looker.env(netoff=True, KD_LOOK_DROP=drop))


def asked(looker: Any, method: str, ends: str) -> int:
    return len([r for r in looker.requests() if r["look"] and r["method"] == method and r["path"].split("?")[0].endswith(ends)])


@pytest.mark.parametrize("on,first,times", [(r"^GET /api/v1/jobs/", 2, 1), (r"^GET /api/v1/jobs/", 2, 6), (r"^GET .*/rows", 1, 1),
                                            (r"^GET /api/v1/comparisons/", 1, 1)],
                         ids=["while-a-run-plays", "six-in-a-row", "the-rows-after-it", "the-result"])
def test_a_read_that_got_no_answer_is_asked_again(lookers: Any, on: str, first: int, times: int) -> None:
    """The demo runs to its verdict as if nothing had happened: six steps, each run started once."""
    looker = lookers(with_demo=True)
    machine = lk.machine(looker)
    done = demo(looker, on, first, times)
    assert done.code == 0 and cli.UNEXPECTED not in done.text, done.text[-1500:]
    assert "6 of 6 ──" in done.out and SILENT not in done.text
    assert len(looker.sweeps(dry=False)) == 2 and asked(looker, "POST", "/start") == 2, "each of the two runs is started once"
    assert lk.left_behind(looker, machine, looker.tmp / "work") == []


@pytest.mark.parametrize("on,first", [(r"^GET /api/v1/jobs/", 2), (r"^GET .*/rows", 1)], ids=["while-a-run-plays", "after-it"])
def test_a_server_that_stays_silent_is_said_and_what_to_do(lookers: Any, on: str, first: int) -> None:
    """It is asked for some seconds and not for ever. Then one sentence, exit 1, and nothing left."""
    looker = lookers(with_demo=True)
    machine = lk.machine(looker)
    began = time.monotonic()
    done = demo(looker, on, first, 10_000)
    assert done.code == 1 and time.monotonic() - began < 90, done.text[-1500:]
    assert SILENT in " ".join(done.text.split()) and cli.UNEXPECTED not in done.text and "Traceback" not in done.text, done.text[-1500:]
    assert lk.left_behind(looker, machine, looker.tmp / "work") == []


def test_a_call_that_starts_a_run_is_never_sent_twice(lookers: Any) -> None:
    """Whether the server took it is not known, so it is not sent again: the command says the
    server stopped answering."""
    looker = lookers(with_demo=True)
    machine = lk.machine(looker)
    done = demo(looker, r"^POST .*/start$", 1, 1)
    assert done.code == 1 and SILENT in " ".join(done.text.split()) and cli.UNEXPECTED not in done.text, done.text[-1500:]
    assert asked(looker, "POST", "/start") == 1 and looker.sweeps(dry=False) == []
    assert lk.left_behind(looker, machine, looker.tmp / "work") == []


def test_a_look_at_a_repo_asks_again_too(lookers: Any, samples: Any) -> None:
    sample = samples()
    looker = lookers(home=sample.home)
    drop = json.dumps({"on": r"^GET ", "from": 1, "times": 2})
    done = looker.run("--work", str(looker.tmp / "work"), ".", cwd=sample.folder, env=looker.env(KD_LOOK_DROP=drop))
    assert done.code == 0 and s.REMOVED in done.out and cli.UNEXPECTED not in done.text, done.text[-1500:]
