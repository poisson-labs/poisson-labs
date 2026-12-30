"""A job that recorded one conversation for a pinned test ends on the step that makes the test.

`poisson approve` and the chat print `/pin` with the job's name, the chat runs it on Enter, and
neither reads a verdict: the recording measured no change.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any

import pytest

from f4_run_server import API, RUN_IT, SYSTEM, Stand, env_for, home_for
from f4_support import Box
from test_f4_run_screen import started

JOB = f"{SYSTEM}-pinjob-1"
DONE = re.compile(r"(?m)^\s*done\s")


@pytest.fixture
def stand(box: Box) -> Iterator[Stand]:
    made = Stand()
    home_for(box, made)
    box.setup()
    made.plan("plan-1", kind="pin", job=None)
    made.next_plan = made.plans["plan-1"]
    yield made
    made.close()


def recorded(stand: Stand) -> None:
    """The one job there is ends as a recording for a pinned test does."""
    with stand.lock:
        stand.jobs["job-1"].update(kind="pin", result={"kind": "recording", "name": JOB})
    stand.finish("job-1")


def compared(stand: Stand) -> list[str]:
    return [one.path for one in stand.seen if one.path.startswith(f"{API}/systems/{SYSTEM}/comparisons")]


def test_approve_goes_on_to_the_pinned_test(box: Box, stand: Stand) -> None:
    with box.terminal(args=["approve", "plan-1"], env=env_for(box)) as term:
        term.wait_for(RUN_IT, timeout=20)
        term.type("y")
        term.wait_for(lambda _: bool(stand.jobs), timeout=20)
        recorded(stand)
        assert term.left(30) == 0
        text = "\n".join(term.screen.logical())
    assert re.search(rf"(?m)^next\s+poisson, then /pin {JOB}\s*$", text), text
    assert "/verdict" not in text, text


def test_the_chat_goes_on_to_the_pinned_test(box: Box, stand: Stand) -> None:
    with box.terminal(env=env_for(box, TERM="dumb")) as term:
        term.wait_for("›", timeout=30)
        term.submit(f"/plan pin {SYSTEM}-compare-1 --scenario late --seed 4")
        term.wait_for(RUN_IT, timeout=20)
        before = len(compared(stand))
        started(term, stand)
        recorded(stand)
        term.wait_for(lambda s: DONE.search("\n".join(s.logical())) is not None, timeout=20)
        term.wait_for(f"/pin {JOB}", timeout=5)
        text = "\n".join(term.screen.logical())
        read = len(compared(stand)) - before
        term.submit("")
        term.wait_for(lambda _: any(one.method == "POST" and one.path.endswith("/pins") for one in stand.seen), timeout=20)
        term.leave()
    after = text[[m.start() for m in DONE.finditer(text)][-1]:]
    assert re.search(rf"(?m)^\s*next\s+/pin {JOB}\s*$", after), after
    assert read == 0, "a verdict was read"
    (sent,) = [one.body for one in stand.seen if one.method == "POST" and one.path.endswith("/pins")]
    assert sent == {"from": JOB}
