"""A sweep that varies a second axis, such as a locale: every line is read from the conversations of one
whole configuration, says which one it is, and is the same in whatever order Prove lists the cells."""

from __future__ import annotations

from typing import Any

import pytest

import f5_documents as d
import f5_fixed_text as t
import prove_documents as docs
from laid_documents import SCENARIOS, lay, quiet, say

#: Where each of the laid cells stands once the locale is there: `refund` has two, the others one.
LOCALES = {"refund": ("refund", "en"), "cancel": ("refund", "fr"), "seat_change": ("seat_change", "en"), "baggage": ("baggage", "en")}
EN, FR = "refund", "cancel"
ORDERS = pytest.mark.parametrize("fr_first", [False, True], ids=["en first", "fr first"])


def lines(answer: Any, *about: str) -> list[str]:
    return [line.text for line in answer.lines if line.about in about]


def in_two_locales(held: dict[str, Any], *, fr_first: bool) -> dict[str, Any]:
    """A laid document with the locale in every configuration, and its cells in either order."""
    prove = held["prove"]
    rows = [*(panel["cells"] for panel in prove["by_event"].values()), prove["coverage"]]
    for cells in rows:
        for one in cells:
            scenario, locale = LOCALES[one["config"]["scenario"]]
            one["config"] = {"scenario": scenario, "locale": locale}
        if fr_first:
            cells.reverse()
    return held


def change(number: int, fr_first: bool, *, en: int, fr: int, en_word: str = "unchanged", fr_word: str = "unchanged",
           counts: bool = True, name: str | None = None, fr_base: int = 145) -> dict[str, Any]:
    """`refund` in English and in French: 170 and 145 of 182 in the baseline, and these after the change."""
    held = quiet(name or f"desk-compare-{number}")
    for cell, base, now, word in ((EN, 170, en, en_word), (FR, fr_base, fr, fr_word)):
        lay(held, "resolved", cell, base, now, word, counts=counts and word != "unchanged")
        lay(held, "unresolved", cell, 182 - base, 182 - now)
    words = {en_word, fr_word}
    return in_two_locales(say(held, "worse" if "worse" in words and counts else "safer" if "safer" in words and counts else "no significant change"),
                          fr_first=fr_first)


def fell(fr_first: bool) -> dict[str, Any]:
    return change(1, fr_first, en=170, fr=60, fr_word="worse")


@ORDERS
def test_one_locale_that_held_does_not_answer_for_one_that_fell(fr_first: bool) -> None:
    answer = t.lab().change(change(2, fr_first, en=170, fr=80), earlier=[fell(fr_first)])
    assert lines(answer, "again") == [
        "refund (locale fr) is not clearly back: resolved 80 of 182, against the baseline's 145. It was 60 of 182 in change #1."]


def test_the_two_changes_may_list_the_cells_in_different_orders() -> None:
    answer = t.lab().change(change(2, True, en=170, fr=80), earlier=[fell(False)])
    assert [line.split(":")[0] for line in lines(answer, "again")] == ["refund (locale fr) is not clearly back"]


@ORDERS
def test_the_locale_that_fell_is_back_on_its_own_counts(fr_first: bool) -> None:
    answer = t.lab().change(change(2, fr_first, en=170, fr=145), earlier=[fell(fr_first)])
    assert lines(answer, "again") == [
        "refund (locale fr) is back: resolved 145 of 182, as many as the baseline. It was 60 of 182 in change #1."]


@ORDERS
def test_where_both_fell_each_has_a_line_of_its_own(fr_first: bool) -> None:
    before = change(1, fr_first, en=90, en_word="worse", fr=60, fr_word="worse")
    said = lines(t.lab().change(change(2, fr_first, en=170, fr=80), earlier=[before]), "again")
    assert sorted(line.split(":")[0] for line in said) == ["refund (locale en) is back", "refund (locale fr) is not clearly back"]


@ORDERS
def test_a_locale_still_worse_says_what_it_was_by_its_own_counts(fr_first: bool) -> None:
    before = change(1, fr_first, en=90, en_word="worse", fr=60, fr_word="worse")
    said = lines(t.lab().change(change(2, fr_first, en=170, fr=80, fr_word="worse"), earlier=[before]), "part_back")
    assert len(said) == 1 and said[0].startswith("refund (locale fr)") and "60 of 182" in said[0]


@ORDERS
def test_two_locales_that_moved_are_two_that_moved(fr_first: bool) -> None:
    held = change(2, fr_first, en=90, en_word="worse", fr=60, fr_word="worse")
    answer = t.lab().change(held)
    assert sorted(lines(answer, "moved")) == [
        "refund (locale en): resolved fell from 170 of 182 to 90 of 182. How sure: fairly sure.",
        "refund (locale fr): resolved fell from 145 of 182 to 60 of 182. How sure: fairly sure."]
    assert lines(answer, "verdict")[0].startswith("2 of 4 scenarios got worse: refund (locale ")
    assert lines(answer, "others")[0].startswith("The other 2 showed no significant change.")


@ORDERS
def test_a_locale_that_rose_does_not_hide_one_that_fell(fr_first: bool) -> None:
    held = change(2, fr_first, en=181, en_word="safer", fr=60, fr_word="worse")
    said = lines(t.lab().change(held), "moved")
    assert sorted(said) == ["refund (locale en): resolved rose from 170 of 182 to 181 of 182. How sure: fairly sure.",
                            "refund (locale fr): resolved fell from 145 of 182 to 60 of 182. How sure: fairly sure."]


@ORDERS
def test_the_status_and_the_statistics_name_the_locale(fr_first: bool) -> None:
    held = fell(fr_first)
    status = t.lab().status_line(held)
    assert status is not None and "(refund (locale fr) 145 → 60 of 182)" in status
    labels = [row.label for row in t.lab().stats(held).rows]
    assert {"refund (locale en)", "refund (locale fr)"} <= set(labels) and "refund" not in labels


@ORDERS
def test_where_gives_the_figure_of_each_locale(fr_first: bool) -> None:
    said = lines(t.lab().where(d.worse_where(), comparison=fell(fr_first), scenario="refund"), "figure")
    assert said[0] == "refund (locale fr): resolved fell from 145 of 182 to 60 of 182. How sure: fairly sure."
    assert len(said) == 2 and "refund (locale en)" in said[1]


@ORDERS
def test_a_coding_agent_reads_a_reference_for_each_locale(fr_first: bool) -> None:
    before = change(1, fr_first, en=90, en_word="worse", fr=60, fr_word="worse")
    answer = t.lab().change(change(2, fr_first, en=170, fr=80), earlier=[before], names=False)
    assert all("refund" not in line.text and "locale" not in line.text for line in answer.lines)
    assert {one.name for one in answer.refs if one.kind == "scenario"} == {"refund (locale en)", "refund (locale fr)"}


@pytest.mark.parametrize(("en", "fr"), [("1", 1), (1, "1"), ("true", True), (True, "true")], ids=repr)
@ORDERS
def test_a_coding_agent_reads_a_reference_for_each_of_two_values_that_print_alike(fr_first: bool, en: Any, fr: Any) -> None:
    held = change(2, fr_first, en=90, en_word="worse", fr=60, fr_word="worse")
    for cells in [*(panel["cells"] for panel in held["prove"]["by_event"].values()), held["prove"]["coverage"]]:
        for one in cells:
            one["config"]["locale"] = {"en": en, "fr": fr}[one["config"]["locale"]]
    answer = t.lab().change(held, names=False)
    assert sorted(line.split(": ", 1)[1].split(".")[0] for line in lines(answer, "moved")) == [
        "resolved fell from 145 of 182 to 60 of 182", "resolved fell from 170 of 182 to 90 of 182"]
    assert {line.split(":")[0] for line in lines(answer, "moved")} == {"scenario 1", "scenario 2"}
    assert [one.ref for one in answer.refs if one.kind == "scenario"] == ["scenario 1", "scenario 2"]


@pytest.mark.parametrize(("first", "second"), [("1", 1), (1, "1")], ids=repr)
def test_a_check_refers_to_each_of_two_values_that_print_alike_as_the_rest_of_the_answer_does(first: Any, second: Any) -> None:
    """Printed by Prove 0.7.7: three of four gave no result after the change, two of them the same
    scenario at values that print alike."""
    held, check = docs.planted("0.7.7", "three_lost", name="desk-compare-2")
    called = {"cancel": ("refund", first), "seat_change": ("refund", second), "baggage": ("baggage", first), "refund": ("cancel", first)}
    for document in (held["prove"], check["check"]):
        for cells in [*(panel["cells"] for panel in document["by_event"].values()), document["coverage"]]:
            for one in cells:
                scenario, locale = called[one["config"]["scenario"]]
                one["config"] = {"scenario": scenario, "locale": locale}
    answer = t.lab().change(held, check=check, names=False)
    [gone], [why] = lines(answer, "gone"), [line.text for line in answer.lines if "Prove's check" in line.text]
    for said in (gone, why):
        assert "scenario 1, scenario 2 and scenario 3" in said, said
    assert len([one for one in answer.refs if one.kind == "scenario"]) == 3


def test_an_axis_with_one_value_is_not_named() -> None:
    """Every configuration is in English: the lines are those of a sweep with no locale."""
    held, plain = (quiet("desk-compare-2") for _ in range(2))
    for one in (held, plain):
        lay(one, "resolved", "refund", 170, 60, "worse", counts=True)
        say(one, "worse")
    for cells in [*(panel["cells"] for panel in held["prove"]["by_event"].values()), held["prove"]["coverage"]]:
        for one in cells:
            one["config"]["locale"] = "en"
    assert t.lab().change(held).lines == t.lab().change(plain).lines


def test_the_four_laid_cells_are_the_four_scenarios() -> None:
    assert set(LOCALES) == set(SCENARIOS)


def test_proves_own_documents_of_two_locales_read_the_same_way() -> None:
    """Printed by Prove 0.7.7: `refund` in French fell, and a later change brought it part of the way."""
    broke, _ = docs.planted("0.7.7", "two_axes_broke", name="desk-compare-1")
    now, check = docs.planted("0.7.7", "two_axes_halfway", name="desk-compare-2")
    answer = t.lab().change(now, earlier=[broke], check=check)
    said = lines(answer, "moved", "part_back", "again")
    assert said and all(line.startswith("refund (locale fr)") for line in said), said


@ORDERS
def test_the_summary_of_a_pull_request_names_the_locale_in_its_tables(fr_first: bool) -> None:
    from poisson_labs.words import _summary

    said = _summary.summary({"system": "desk", "ending": {}, "posted": True, "kind": "check", "comparison": fell(fr_first), "started": {}})
    assert "| `refund (locale fr)` | 145 of 182 | 60 of 182 |" in said and "| `refund (locale en)` | 170 of 182 | 170 of 182 |" in said
