"""Two cases of the read tools held apart from the main where tests: a where read the local
server cannot scope to one scenario, and a local server of an older contract.

**Where with no scenario filter.** When a where read is asked for one
scenario of a run that holds several, the local server refuses it: 409 `refused`,
`no_scenario_filter`, because Trace cannot scope it. `where_runs_die` then answers not ready,
saying in plain words that Trace cannot look at one scenario of this run yet; the next line
offers the reading of the whole run, named as the whole run; and nothing is passed off as one
scenario's result. The main where tests (F6.100 to F6.107) are unchanged by this: their stand-in
server answers per scenario, as the contract's `?scenario=` says.

**KT11** (F6.90): the line for a local server of an older contract, to the character.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

import f6r_expect as e
import f6r_support as s
from f6r_backend import Backend, World, worse_world
from f6r_support import Lab

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "f0_server"))

SCENARIO = "refund_request"
BASE, ARM = "cs-agents-base-1", "cs-agents-arm-3"
#: The sentence the built local server gave for the refusal until it passed Trace's own filter;
#: the stand-in server below still gives it.
TRACE_NO_FILTER = "Trace cannot read one scenario of a run yet: it has no scenario filter. Ask with no scenario for the whole run."
NOT_READY = "Trace cannot look at one scenario of this run yet, so there is no reading for scenario 1 on its own."
WHOLE_RUN = "The whole run can be read instead: that reading covers every scenario in the run together."
NEXT = "where_runs_die with run set to the name in the list read, for the whole run"
OLDER = "This needs a local server that speaks contract 1.1."


class NoFilter(Backend):
    """The stand-in local server, refusing what the built one refuses: a where read of one
    scenario of a run that holds several (every run of the worse world does)."""

    def _refuse(self, s: Any) -> Any:
        if s.query.get("scenario") is not None:
            return self._error(409, "refused", TRACE_NO_FILTER, "no_scenario_filter")
        return None


def _wrap(name: str) -> None:
    plain = getattr(Backend, name)

    def answer(self: NoFilter, s: Any, m: Any, b: Any) -> Any:
        return self._refuse(s) or plain(self, s, m, b)

    setattr(NoFilter, name, answer)


for _name in ("_O36", "_O37"):
    _wrap(_name)


@pytest.fixture
def no_filter(tmp_path: Path) -> Any:
    """A project whose local server refuses a where read of one scenario of a run that holds
    several, as the built one did while Trace had no scenario filter."""
    made: list[Lab] = []

    def make(world: World | None = None) -> Lab:
        (tmp_path / str(len(made))).mkdir()
        lab = Lab(tmp_path / str(len(made)), world)
        lab.backend.close()
        lab.backend = NoFilter(world if world is not None else worse_world())
        lab.address = lab.backend.address
        lab.serve_address()
        (lab.home / "service.token").write_text(lab.backend.token + "\n", encoding="utf-8")
        made.append(lab)
        return lab

    yield make
    for lab in made:
        lab.close()


ASKED = [
    ("the scenario chosen by rule", {}, ARM),
    ("a scenario named", {"scenario": SCENARIO}, ARM),
    ("a scenario of a change named", {"scenario": "lost_bag", "change": "2"}, "cs-agents-arm-2"),
    ("a scenario of a run named", {"scenario": SCENARIO, "run": BASE}, BASE),
    ("with a hazard ratio", {"max_hazard_ratio": 1.5}, ARM),
]


@pytest.mark.parametrize(("what", "given", "run"), ASKED, ids=[what for what, _, _ in ASKED])
def test_f6_where_with_no_scenario_filter_answers_not_ready(no_filter: Any, what: str, given: dict[str, Any], run: str) -> None:
    """Not ready, in plain words; the next line offers the whole-run reading, named
    as the whole run. The result has the shape every answer shares, with no document: nothing was
    read."""
    lab = no_filter()
    call = lab.one("where_runs_die", given, sent=True)
    doc = call.doc
    assert doc["result"] == "none_yet" and call.is_error is False and doc["refusal"] is None
    assert doc["answer"]["word"] == "not ready"
    assert s.sentences(doc["answer"]) == [NOT_READY, WHOLE_RUN]
    assert doc["answer"]["lines"] == [{"about": "whole_run", "sentence": WHOLE_RUN, "next": None}]
    assert doc["answer"]["next"] == NEXT
    assert doc["where"] is None and doc["ran"] is None and doc["trimmed"] is None
    assert tuple(doc) == (*s.HEAD, "where") and tuple(doc["lists"]) == s.LISTS["where_runs_die"]
    assert json.loads(call.sent) == doc


@pytest.mark.parametrize(("what", "given", "run"), ASKED, ids=[what for what, _, _ in ASKED])
def test_f6_where_with_no_scenario_filter_passes_nothing_off_as_one_scenarios_result(no_filter: Any, what: str, given: dict[str, Any], run: str) -> None:
    """Nothing is passed off as one scenario's result: no step, no count, no figure, no seed and
    no verdict word, in `answer` or in `lists`; and nothing more is asked of the server once it
    has refused: no rows, no pair, no second where read."""
    lab = no_filter()
    doc = lab.one("where_runs_die", given).doc
    text = s.answer_text(doc["answer"])
    assert not any(ch.isdigit() for ch in text.replace("scenario 1", "").replace(doc["answer"]["open"] or "", ""))
    assert s.verdict_words_in(text) == []
    for phrase in ("ended at step", "Seed ", "How sure", "points", "smallest change", "conversations", "Step "):
        assert phrase not in text, phrase
    lists = doc["lists"]
    assert lists["step"] is None and lists["steps"] == {"items": [], "left_out": 0}
    assert lists["worth_opening"] is None and lists["trace_comparison"] is None
    wanted = given.get("scenario", SCENARIO)
    assert lists["scenario"] == {"ref": "scenario 1", "name": wanted}
    assert wanted not in text, "the scenario's name is data, and is in no sentence"
    where_reads = lab.backend.reads("O36", "O37")
    assert len(where_reads) == 1 and where_reads[0].query.get("scenario") == wanted
    assert lab.backend.reads("O38", "O44", "O40") == []


@pytest.mark.parametrize(("what", "given", "run"), ASKED, ids=[what for what, _, _ in ASKED])
def test_f6_the_whole_run_reading_offered_is_there_and_reads_as_the_whole_run(no_filter: Any, what: str, given: dict[str, Any], run: str) -> None:
    """The offer is one a coding agent can take: `lists.read` names the run, and
    `where_runs_die` with that run and no scenario answers for the whole run, saying so."""
    lab = no_filter()
    first = lab.one("where_runs_die", given).doc
    assert first["lists"]["read"] == {"kind": "run", "name": run, "number": None}
    lab.forget()
    whole = lab.one("where_runs_die", {"run": first["lists"]["read"]["name"]}).doc
    assert whole["result"] == "answered" and whole["answer"]["word"] == "ended"
    assert "in this run" in whole["answer"]["headline"] and whole["lists"]["scenario"] is None
    assert "scenario 1" not in s.answer_text(whole["answer"]), "the whole run's reading names no scenario"
    assert all("scenario" not in seen.query for seen in lab.backend.reads("O36"))
    assert whole["answer"]["headline"] == e.said(e.where(lab, run=run)[0])[0]


def test_f6_a_change_in_which_none_moved_is_still_read_whole(no_filter: Any) -> None:
    """Where no scenario is asked of the server, nothing is refused: change #2, in which no
    scenario moved, is read as the whole run, as F6.100 holds."""
    lab = no_filter()
    doc = lab.one("where_runs_die", {"change": "2"}).doc
    assert doc["result"] == "answered"
    assert doc["answer"]["headline"] == "No scenario moved in change #2, so this is the whole run."


def test_f6_a_run_that_holds_the_scenario_alone_is_read_as_before(tmp_path: Path) -> None:
    """The server answers a one-scenario read of a run that holds that scenario alone. Then
    there is no refusal, and the answer is the one F6.100 to F6.107 hold."""
    lab = Lab(tmp_path)
    try:
        doc = lab.one("where_runs_die", {"scenario": SCENARIO}).doc
        assert doc["result"] == "answered" and doc["answer"]["word"] == "ended"
    finally:
        lab.close()


def test_f6_another_refusal_of_a_where_read_is_passed_through_as_it_was(tmp_path: Path) -> None:
    """Only `no_scenario_filter` is the not-ready answer. Any other 409 is the server's own
    refusal, verbatim (F6.90)."""
    refusal = (409, "refused", "record_damaged", "PCT-SENTENCE a record here could not be read.", None)
    lab = Lab(tmp_path, fail={"O37": refusal})
    try:
        doc = lab.one("where_runs_die", {"scenario": SCENARIO}).doc
        assert doc["result"] == "refused"
        assert doc["refusal"] == {"error": "refused", "reason": "record_damaged", "sentence": refusal[3], "next": None}
    finally:
        lab.close()


def test_f6_where_for_one_scenario_through_the_built_local_server_is_answered(tmp_path: Path) -> None:
    """Lane S: the lab's real local server, on the contract fixture, reads one scenario of a run
    that holds several through Trace's own filter, so `where_runs_die` answers for that scenario.
    The not-ready answer above is for a server that refuses the read, which the built one no
    longer does (it passes `--scenario` to Trace, poisson-trace 0.3.0 and later)."""
    from test_f6r_fixture import Served

    it = Served(tmp_path)
    try:
        scenario = "refund-simple"
        read = it.lab.api.get("/comparisons/cs-agents-compare-12/where", query={"scenario": scenario})
        assert read.status == 200, "the built server does not read one scenario of a run that holds several"
        for side in ("before", "after"):
            assert read.json[side]["where"]["scenario"]["name"] == scenario
        (call,) = it.ask(("where_runs_die", {"scenario": scenario}))
        doc = call.doc
        assert doc["result"] == "answered" and doc["answer"]["word"] == "ended", s.sentences(doc["answer"])
        assert NOT_READY not in s.sentences(doc["answer"]) and WHOLE_RUN not in s.sentences(doc["answer"])
        assert doc["lists"]["scenario"] == {"ref": "scenario 1", "name": scenario}
        assert doc["lists"]["read"] == {"kind": "change", "name": "cs-agents-compare-12", "number": 12}
        for side in ("before", "after"):
            assert doc["where"][side]["where"]["scenario"]["name"] == scenario
        commands = [c for c in it.lab.ran("poisson-trace") if c[0] == "where"]
        assert commands and all(c[c.index("--scenario") + 1] == scenario for c in commands), commands
    finally:
        it.close()


# --- KT11 -------------------------------------------------------------------------------------------


def test_f6_90_kt11_the_older_contract_line_to_the_character(tmp_path: Path) -> None:
    """F6.90 (KT11): a call the local server answers `not_in_this_version` is `refused`, with
    F5's line naming the contract version the call needs, in place of the server's sentence, and
    no `next`."""
    lab = Lab(tmp_path, older=["O33", "O36", "O37", "O44"])
    try:
        made = lab.ask(("verdict", {}), ("where_runs_die", {}), ("where_runs_die", {"run": ARM}), ("evidence", {"scenario": SCENARIO}))
        for call in made:
            assert call.doc["result"] == "refused" and call.is_error is False
            assert call.doc["refusal"] == {"error": "not_in_this_version", "reason": None, "sentence": OLDER, "next": None}
        assert OLDER == e.lab_words().older_server_line("1.1")
    finally:
        lab.close()
