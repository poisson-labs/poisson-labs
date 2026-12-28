"""The check line is said for a `fail_on` the repo wrote, and for no other.

Prove's `check/1` holds `fail_on` as `worse`, `any`, `higher` or `lower`, and that word is there
when the repo sets nothing: it is Prove's own default, and no rule anyone wrote. O35 serves the
word then, and a repo's list when poisson.toml holds one. The line appears for the list alone.
"""

from __future__ import annotations

from typing import Any

import pytest

import f5_documents as d
import f5_fixed_text as t


def o35(document: Any, fail_on: Any) -> dict[str, Any]:
    return {"schema": "poisson.api.check/1", "check": document, "fail_on": fail_on}


def checks(check: Any) -> list[str]:
    prove = d.diff("worse", d.panel("resolved", [d.cell("refund_request", "worse", before=(11, 12), after=(4, 12), q=0.0004, mde=0.25),
                                                 d.cell("steady_0", before=(9, 12), after=(9, 12), mde=0.1684)]))
    answer = t.lab().verdict(d.comparison(prove, label="tighten the refund prompt"), check=check)
    return [line for line in t.said(answer) if "check" in line]


@pytest.mark.parametrize("word", ["worse", "any", "higher", "lower"])
def test_the_check_line_is_not_said_for_proves_one_word(word: str) -> None:
    assert d.check(False, fail_on=word)["fail_on"] == word
    assert checks(o35(d.check(False, fail_on=word), word)) == []
    assert checks(o35(d.check(True, fail_on=word), word)) == []


@pytest.mark.parametrize("word", ["worse", "any", "higher", "lower"])
def test_the_check_line_is_said_for_a_list_the_repo_wrote(word: str) -> None:
    assert checks(o35(d.check(False, fail_on=word), [word])) == [t.CHECK_FAILS]
    assert checks(o35(d.check(True, fail_on=word), [word])) == [t.CHECK_HOLDS]


@pytest.mark.parametrize("nothing", [None, "", [], 0, {}])
def test_no_check_line_when_no_fail_on_is_given(nothing: Any) -> None:
    assert checks(o35(d.check(False), nothing)) == []


def test_no_check_line_for_a_word_with_no_check_document() -> None:
    assert checks(o35(None, "worse")) == []
