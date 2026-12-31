"""A scenario the baseline never ran is named wherever an answer about the comparison is given,
the capped one included, and it is not counted among those that were not run."""

from __future__ import annotations

import pytest

import f5_documents as d
import f5_fixed_text as t

LINE = "tray-credit was not compared: the baseline never ran it."
TESTED = {"not_run": ["tray-credit"], "not_in_baseline": ["tray-credit"]}


def _said(answer: object) -> list[str]:
    return [line.text for line in answer.lines]


@pytest.mark.parametrize("names", [True, False], ids=["with names", "with none"])
@pytest.mark.parametrize("call", ["verdict", "stats"])
def test_a_comparison_stopped_by_its_cap_names_it(call: str, names: bool) -> None:
    answer = getattr(t.lab(), call)(d.comparison(None, stopped="cap", tested=TESTED), names=names)
    assert answer.word == "stopped"
    wanted = LINE if names else LINE.replace("tray-credit", "scenario 1")
    assert _said(answer).count(wanted) == 1, _said(answer)
    if not names:
        assert "tray-credit" in str(answer.refs) and "tray-credit" not in " ".join(_said(answer))


def test_one_left_out_for_another_reason_is_still_counted_as_not_run() -> None:
    tested = {"not_run": ["tray-credit", "sc-slow"], "not_in_baseline": ["tray-credit"]}
    said = _said(t.lab().verdict(d.comparison(d.worse_diff(), tested=tested)))
    assert said.count(LINE) == 1 and "1 scenario was not run." in said, said
