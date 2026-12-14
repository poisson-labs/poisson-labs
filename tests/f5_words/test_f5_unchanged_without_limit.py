"""The limit when an unchanged scenario has no detection limit.

From poisson-prove 0.7.2 a `diff/1` panel's `max_mde_unchanged` is also null when a scenario that
showed no significant change has no detection limit in either direction. The new key
`n_unchanged_without_limit` counts those scenarios and `max_mde_unchanged_cell` names the first.
Such a run did not have every scenario move: a change of any size could have gone unseen in
that scenario. A count of 0, or a document without the key (0.7.1 and older), keeps the reading
that a null limit means every scenario moved.
"""

from __future__ import annotations

import copy
from typing import Any

import pytest

import f5_documents as d
import f5_fixed_text as t
import f5_support as s

NO_LIMIT = "Every scenario moved significantly, so there is no scenario left to state a limit from."
ONE = "{first} showed no significant change but has no detection limit, so there is no limit to state for this {of}."
MANY = ("{n} scenarios showed no significant change but have no detection limit (the first is {first}), "
        "so there is no limit to state for this {of}.")
UNNAMED_ONE = "1 scenario showed no significant change but has no detection limit, so there is no limit to state for this {of}."
UNNAMED_MANY = "{n} scenarios showed no significant change but have no detection limit, so there is no limit to state for this {of}."
MOVED_LINE = "refund_request: resolved fell from 11 of 12 to 4 of 12. How sure: very sure."


def _no_limit(cell: dict[str, Any]) -> None:
    """A cell with no detection limit in either direction, as Prove 0.7.2 writes one."""
    cell.update(mde=None, mde_rise=None, mde_fall=None, mde_rise_note="too few events to flag a rise",
                mde_fall_note="too few events to flag a fall")


def prove_072(*without: str, first: str | None = None, count: Any = "from the cells", verdict: str = "worse") -> dict[str, Any]:
    """The worse comparison's `diff/1` as Prove 0.7.2 writes it: the scenarios named in `without`
    have no limit, `max_mde_unchanged` is null, `max_mde_unchanged_cell` names `first` (the first
    of `without` unless given) and `n_unchanged_without_limit` counts them."""
    prove = d.worse_diff()
    prove["verdict"] = verdict
    panel = prove["by_event"]["resolved"]
    for cell in panel["cells"]:
        if cell["config"]["scenario"] in without:
            _no_limit(cell)
    named = first if first is not None else (without[0] if without else None)
    panel.update(max_mde_unchanged=None, max_mde_unchanged_cell=None if named is None else d.config_hash(named),
                 n_unchanged_without_limit=len(without) if count == "from the cells" else count)
    return prove


def said(comparison: dict[str, Any], **how: Any) -> list[str]:
    return t.said(t.lab().verdict(comparison, **how))


# --- the one sentence ------------------------------------------------------------------------------


def test_the_limit_sentence_names_the_first_scenario_with_no_limit() -> None:
    lab = s.lab()
    assert lab.limit_sentence(None, without=1, first="irregular_ops") == ONE.format(first="irregular_ops", of="run")
    assert lab.limit_sentence(None, without=3, first="lost_bag") == MANY.format(n=3, first="lost_bag", of="run")


def test_the_limit_sentence_without_a_name_counts_the_scenarios() -> None:
    lab = s.lab()
    assert lab.limit_sentence(None, without=1) == UNNAMED_ONE.format(of="run")
    assert lab.limit_sentence(None, without=2) == UNNAMED_MANY.format(n=2, of="run")


def test_the_limit_sentence_of_an_experiment() -> None:
    lab = s.lab()
    assert lab.limit_sentence(None, of="experiment", without=1, first="lost_bag") == ONE.format(first="lost_bag", of="experiment")
    assert lab.limit_sentence(None, of="experiment", without=2) == UNNAMED_MANY.format(n=2, of="experiment")


def test_a_count_of_0_keeps_every_scenario_moved() -> None:
    lab = s.lab()
    assert lab.limit_sentence(None, without=0) == NO_LIMIT
    assert lab.limit_sentence(None, without=0, first="lost_bag") == NO_LIMIT
    assert lab.limit_sentence(None) == NO_LIMIT


def test_a_number_is_stated_whatever_the_count() -> None:
    """The count is read only with a null limit: a limit Prove gives is always stated."""
    lab = s.lab()
    assert lab.limit_sentence(0.1684, without=2, first="lost_bag") == lab.limit_sentence(0.1684)


def test_the_new_sentences_hold_no_forbidden_word_and_never_say_every_scenario_moved() -> None:
    lab = s.lab()
    for sentence in (lab.limit_sentence(None, without=1, first="irregular_ops"), lab.limit_sentence(None, without=4),
                     lab.limit_sentence(None, of="experiment", without=1)):
        assert s.forbidden_in(sentence) == []
        assert "every scenario moved" not in sentence.lower() and "moved significantly" not in sentence
        assert sentence.endswith(".") and "\n" not in sentence


# --- verdict() -------------------------------------------------------------------------------------


def test_verdict_says_an_unchanged_scenario_has_no_limit_and_names_it() -> None:
    lines = said(d.comparison(prove_072("irregular_ops")))
    assert lines[0].startswith("1 of 4 scenarios got worse")
    assert MOVED_LINE in lines
    assert ONE.format(first="irregular_ops", of="run") in lines
    assert NO_LIMIT not in lines


def test_verdict_names_the_cell_prove_names_not_the_first_in_its_list() -> None:
    prove = prove_072("lost_bag", "irregular_ops", first="irregular_ops")
    order = d.prove_order(prove)
    assert order.index("lost_bag") < order.index("irregular_ops"), "the fixture no longer puts the other first"
    lines = said(d.comparison(prove))
    assert MANY.format(n=2, first="irregular_ops", of="run") in lines
    assert NO_LIMIT not in lines


def test_verdict_counts_without_a_name_when_the_cell_is_not_in_the_panel() -> None:
    prove = prove_072("lost_bag", "irregular_ops")
    prove["by_event"]["resolved"]["max_mde_unchanged_cell"] = "cfg-not-a-cell"
    assert UNNAMED_MANY.format(n=2, of="run") in said(d.comparison(prove))
    prove["by_event"]["resolved"]["max_mde_unchanged_cell"] = None
    assert UNNAMED_MANY.format(n=2, of="run") in said(d.comparison(prove))


def test_verdict_in_the_reference_form_refers_to_the_scenario() -> None:
    answer = t.lab().verdict(d.comparison(prove_072("irregular_ops")), names=False)
    ref = next(one.ref for one in answer.refs if one.kind == "scenario" and one.name == "irregular_ops")
    assert ONE.format(first=ref, of="run") in t.said(answer)
    assert not any("irregular_ops" in line for line in t.said(answer))


def test_verdict_too_small_to_tell_leads_with_the_new_line() -> None:
    cells = [d.cell(name, mde=0.2) for name in d.SCENARIOS]
    _no_limit(cells[2])
    prove = d.diff("too small to tell", d.panel("resolved", cells, max_mde_unchanged=None,
                                                 max_mde_unchanged_cell=d.config_hash(d.SCENARIOS[2]), n_unchanged_without_limit=1))
    lines = said(d.comparison(prove))
    assert lines[0] == ONE.format(first=d.SCENARIOS[2], of="run")
    assert NO_LIMIT not in lines


@pytest.mark.parametrize("count", (0, None, "absent"))
def test_verdict_keeps_every_scenario_moved_with_a_count_of_0_or_no_count(count: Any) -> None:
    """Prove 0.7.2 with a count of 0, and 0.7.1 and older, which print no count."""
    prove = prove_072(count=0 if count == "absent" else count)
    if count == "absent":
        del prove["by_event"]["resolved"]["n_unchanged_without_limit"]
    lines = said(d.comparison(prove))
    assert NO_LIMIT in lines
    assert not any("no detection limit" in line for line in lines)


def test_verdict_keeps_todays_limit_when_prove_gives_a_number() -> None:
    prove = d.worse_diff()
    prove["by_event"]["resolved"]["n_unchanged_without_limit"] = 0
    lab = t.lab()
    assert lab.limit_sentence(prove["by_event"]["resolved"]["max_mde_unchanged"]) in said(d.comparison(prove))


@pytest.mark.parametrize("count", (True, -1, 1.5, "1"))
def test_verdict_reads_a_count_that_is_not_a_whole_number_as_no_count(count: Any) -> None:
    lines = said(d.comparison(prove_072("irregular_ops", count=count)))
    assert NO_LIMIT in lines


# --- where(), for the whole run --------------------------------------------------------------------


def test_where_for_the_whole_run_says_an_unchanged_scenario_has_no_limit() -> None:
    held = d.comparison(prove_072("irregular_ops"))
    whole = t.said(t.lab().where(d.worse_where(), comparison=held, chosen="none_moved"))
    assert ONE.format(first="irregular_ops", of="run") in whole
    assert NO_LIMIT not in whole


def test_where_for_the_whole_run_keeps_every_scenario_moved_with_no_count() -> None:
    prove = prove_072()
    del prove["by_event"]["resolved"]["n_unchanged_without_limit"]
    whole = t.said(t.lab().where(d.worse_where(), comparison=d.comparison(prove), chosen="none_moved"))
    assert NO_LIMIT in whole


def test_where_for_one_scenario_with_no_limit_keeps_its_own_figure() -> None:
    """A scenario's own figure is its cell's, never the run's line."""
    held = d.comparison(prove_072("irregular_ops"))
    lines = t.said(t.lab().where(d.worse_where(), comparison=held, scenario="seat_change"))
    assert not any("no detection limit" in line for line in lines)


def test_the_documents_are_not_changed_by_reading_them() -> None:
    prove = prove_072("lost_bag", "irregular_ops")
    kept = copy.deepcopy(prove)
    said(d.comparison(prove))
    assert prove == kept
