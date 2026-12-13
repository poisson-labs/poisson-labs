"""A local server that is slow to start: the tools go on waiting while the `poisson up` they
ran is still running, for at most 30 s in all, so a loaded machine is not answered
`unavailable` for a server that is on its way. A `poisson up` that has ended with no server is
still given 10 s and no more (`test_f6r_server.py`)."""

from __future__ import annotations

import stat
import sys
import time

import f6r_support as s
from f6r_support import Lab

#: A `poisson` that writes down how it was run, leaves the server's address after a wait, and
#: only then ends: as `poisson up` does on a machine where the server takes that long to answer.
_SLOW_UP = '''#!{python}
import json, os, sys, time
here = {harness!r}
with open(os.path.join(here, "up.jsonl"), "a") as out:
    out.write(json.dumps({{"argv": sys.argv[1:], "cwd": os.getcwd(), "at": time.time()}}) + "\\n")
if sys.argv[1:2] == ["up"]:
    time.sleep({wait})
    if {leaves}:
        with open(os.path.join(os.environ["POISSON_LAB_HOME"], "service.address"), "w") as out:
            out.write(open(os.path.join(here, "up_address")).read())
'''


def _slow(lab: Lab, wait: float, *, leaves: bool) -> None:
    lab.stand_in_poisson("nothing")
    program = lab.box.bin / "poisson"
    program.write_text(_SLOW_UP.format(python=sys.executable, harness=str(lab.box.harness), wait=wait, leaves=leaves), encoding="utf-8")
    program.chmod(program.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def test_a_server_still_starting_after_ten_seconds_is_waited_for(lab: Lab) -> None:
    lab.down()
    _slow(lab, 14, leaves=True)
    began = time.monotonic()
    made = lab.one("verdict", {})
    took = time.monotonic() - began
    assert made.doc["result"] == "answered", made.doc.get("refusal")
    assert made.doc["answer"]["lines"][0]["about"] == "server_started"
    assert [up["argv"] for up in lab.ups()] == [["up"]]
    assert 13.0 <= took <= 26.0, f"it waited {took:.1f} s"


def test_a_start_that_never_ends_is_unavailable_after_thirty_seconds(lab: Lab) -> None:
    lab.down()
    _slow(lab, 45, leaves=False)  # longer than the tool waits, and gone soon after the test
    began = time.monotonic()
    made = lab.one("verdict", {})
    took = time.monotonic() - began
    assert made.doc["result"] == "unavailable"
    assert made.doc["refusal"] == {"error": "unavailable", "reason": "server_not_started", "sentence": s.NOT_STARTED,
                                   "next": s.NOT_STARTED_NEXT}
    assert [up["argv"] for up in lab.ups()] == [["up"]]
    assert 28.0 <= took <= 36.0, f"it waited {took:.1f} s"
    assert lab.seen() == [], "a call was made to a server that did not start"
