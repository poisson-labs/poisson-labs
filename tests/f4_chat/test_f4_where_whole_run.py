"""F4's `/where` when Trace cannot read one scenario, and the line for an older local server.
The frozen files are untouched; these are tests beside them.

**Where with no scenario filter.** When `/where` asks for one
scenario of a run that holds several, the local server refuses the read (`no_scenario_filter`:
Trace cannot scope it). `/where` then answers not ready, saying in plain words that Trace cannot
look at one scenario of this run yet; the next line offers the reading of the whole run, named
as the whole run; nothing is passed off as one scenario's result. The frozen `/where` tests
(F4.54, F4.55) still stand.

**KT11**: the line for a local server of an older contract.
"""

from __future__ import annotations

import re
from typing import Any

import pytest

pytest.register_assert_rewrite("f4_verdict_where")

import f4_verdict_where as f  # noqa: E402
from f4_verdict_where import ARM, BASE, SCENARIO, Lab, answer, row  # noqa: E402

pytest_plugins = ("f4_verdict_where",)

TRACE_NO_FILTER = "Trace cannot read one scenario of a run yet: it has no scenario filter. Ask with no scenario for the whole run."
NOT_READY = "Trace cannot look at one scenario of this run yet, so there is no reading for {scenario} on its own."
WHOLE_RUN = "The whole run can be read instead: that reading covers every scenario in the run together."
OLDER = "This needs a local server that speaks contract 1.1."


class NoFilter(f.backend.Backend):
    """The stand-in local server, refusing what the built one refuses: a where read of one
    scenario of a run that holds several."""


def _wrap(name: str) -> None:
    plain = getattr(f.backend.Backend, name)

    def reply(self: Any, s: Any, m: Any, b: Any) -> Any:
        if s.query.get("scenario") is not None:
            return self._error(409, "refused", TRACE_NO_FILTER, "no_scenario_filter")
        return plain(self, s, m, b)

    setattr(NoFilter, name, reply)


for _name in ("_O36", "_O37"):
    _wrap(_name)


@pytest.fixture
def no_filter(labs: Any) -> Lab:
    lab = labs()
    lab.backend.close()
    lab.backend = NoFilter(f.world())
    (lab.home / "service.address").write_text(lab.backend.address + "\n", encoding="utf-8")
    (lab.home / "service.token").write_text(lab.backend.token + "\n", encoding="utf-8")
    return lab


ASKED = [("/where", SCENARIO, ARM), (f"/where {SCENARIO}", SCENARIO, ARM), ("/where lost_bag --change 2", "lost_bag", "cs-agents-arm-2"),
         (f"/where {SCENARIO} --run {BASE}", SCENARIO, BASE), ("/where --hazard-ratio 1.5", SCENARIO, ARM)]


@pytest.mark.parametrize(("line", "scenario", "run"), ASKED, ids=[line for line, _, _ in ASKED])
def test_f4_where_with_no_scenario_filter_answers_not_ready(no_filter: Lab, line: str, scenario: str, run: str) -> None:
    """Not ready, in plain words, then the whole-run reading offered and named as
    the whole run; the `next` row is the command that reads it."""
    lab = no_filter
    lab.quiet()
    lines = answer(lab.script(line))
    said = [one for one in lines if not re.match(r"where\s{2,}", one)]
    assert re.fullmatch(rf"not ready\s{{2,}}{re.escape(NOT_READY.format(scenario=scenario))}", said[0]), said
    assert said[1] == WHOLE_RUN
    assert row(lines, "next") == f"/where --run {run}"
    assert row(lines, "more") is None and row(lines, "ran") is None
    assert TRACE_NO_FILTER not in "\n".join(lines)


@pytest.mark.parametrize(("line", "scenario", "run"), ASKED, ids=[line for line, _, _ in ASKED])
def test_f4_where_with_no_scenario_filter_passes_nothing_off_as_one_scenarios_result(no_filter: Lab, line: str, scenario: str, run: str) -> None:
    """No step, no count, no figure, no seed, no verdict word; and once the server has refused,
    nothing more is asked of it."""
    lab = no_filter
    lab.quiet()
    lines = answer(lab.script(line))
    text = "\n".join(one for one in lines if not re.match(r"(open|next|where)\s{2,}", one))
    assert not any(ch.isdigit() for ch in text), text
    assert f.verdict_words(text) == []
    for phrase in ("ended at step", "worth opening", "Seed ", "How sure", "points", f.THE_PHRASE, "conversations", "so it is the one shown"):
        assert phrase not in text, phrase
    where_reads = lab.reads("O36", "O37")
    assert len(where_reads) == 1 and where_reads[0].query.get("scenario") == scenario
    assert lab.asked("O38", "O44") == []


def test_f4_enter_then_runs_the_whole_run_reading_and_it_reads_as_the_whole_run(no_filter: Lab) -> None:
    """The offer is the last answer's `next`, a listed command: Enter runs it, echoed first, and
    what it prints is the whole run's reading, saying so, with no scenario named."""
    lab = no_filter
    lab.quiet()
    ran = lab.script("/where", "")
    lines = answer(ran)
    at = lines.index(f"› /where --run {ARM}")
    after = "\n".join(lines[at:])
    assert "that did not resolve in this run ended at step" in after
    assert SCENARIO not in after and "not ready" not in after
    assert lab.paths("O36")[0] == f"/runs/{ARM}/where" and "scenario" not in lab.reads("O36")[0].query
    again = lab.script("/where", "", "")
    assert again.out.count("›") == 1, "the whole run's reading has no next of its own"


def test_f4_a_not_ready_answer_teaches_nothing_and_is_not_worded(no_filter: Lab) -> None:
    """As a refusal and a not-measured answer (F4.59): the where note is not shown,
    its item stays not yet done, and no model words an answer that read nothing."""
    lab = no_filter
    lab.box.model(route=[{"command": "/where", "args": []}], word=[{"sentences": ["refund_request ended at issue_refund."]}])
    ran = lab.script("where do my runs die?", "/learn")
    text = "\n".join(answer(ran))
    assert NOT_READY.format(scenario=SCENARIO) in text
    assert f.words().LEARN["where"][:40] not in text and "learned " not in text
    assert lab.box.model_asked("word") == [] and "worded by" not in text
    assert all("not yet" in line for line in text.splitlines() if "/where" in line and "·" in line)


def test_f4_where_of_a_change_in_which_none_moved_is_still_read_whole(no_filter: Lab) -> None:
    lab = no_filter
    lab.quiet()
    lines = answer(lab.script("/where --change 2"))
    assert re.fullmatch(r"ended\s{2,}No scenario moved in change #2, so this is the whole run\.", lines[0])


# --- KT11 -------------------------------------------------------------------------------------------


def test_f4_kt11_a_server_of_an_older_contract_prints_the_line_that_names_the_version(labs: Any) -> None:
    """KT11: against a local server that does not serve a call the command
    needs, the chat prints F5's line naming the contract version, and no verdict word."""
    lab = labs(older=["O33", "O37", "O36"])
    lab.quiet()
    for line in ("/verdict", "/where", f"/where --run {ARM}", "/stats"):
        text = "\n".join(answer(lab.script(line)))
        assert OLDER in text, line
        assert f.verdict_words(text) == [] and "This backend's version" not in text
