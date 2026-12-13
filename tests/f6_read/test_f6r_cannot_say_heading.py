"""The where tool heads Trace's `cannot_say` sentences with the lab's own line.

Trace's `cannot_say` sentences ("On one run, this is a description. …") are its limits, said in
its own words, and none of them says that it is one. `where_runs_die` puts one line of the lab's
own above them, "What Trace cannot say", with the same `about` as the sentences. The sentences
stay verbatim, in Trace's order, one line each (F6.104). No other tool's answer has the line, and
an answer with no sentence of Trace's has none.
"""

from __future__ import annotations

from pathlib import Path

import f5_documents as d
import f6r_support as s
from f6r_backend import worse_world
from f6r_support import Lab

HEADING = "What Trace cannot say"
SCENARIO = "refund_request"
ARM = "cs-agents-arm-3"


def test_the_line_stands_just_above_traces_sentences(tmp_path: Path) -> None:
    lab = Lab(tmp_path, worse_world())
    try:
        for given in ({}, {"run": ARM, "scenario": SCENARIO}, {"max_hazard_ratio": 1.5}):
            lab.forget()
            doc = lab.one("where_runs_die", given).doc
            lines = doc["answer"]["lines"]
            said = [line["sentence"] for line in lines]
            at = said.index(d.CANNOT_SAY[0])
            assert lines[at - 1] == {"about": "cannot_say", "sentence": HEADING, "next": None}, lines[at - 1]
            assert said[at : at + len(d.CANNOT_SAY)] == list(d.CANNOT_SAY)
            assert said.count(HEADING) == 1
    finally:
        lab.close()


def test_no_line_when_trace_gives_no_sentence(tmp_path: Path) -> None:
    world = worse_world()
    world.cannot_say = ()
    lab = Lab(tmp_path, world)
    try:
        doc = lab.one("where_runs_die", {}).doc
        assert HEADING not in s.answer_text(doc["answer"])
    finally:
        lab.close()


def test_the_verdict_tool_has_no_such_line(tmp_path: Path) -> None:
    lab = Lab(tmp_path, worse_world())
    try:
        doc = lab.one("verdict", {}).doc
        assert HEADING not in s.answer_text(doc["answer"])
    finally:
        lab.close()
