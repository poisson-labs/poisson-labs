"""A plan made while Prove cannot be read is not ready, `tool_missing`, before `not_measured`.

Measuring reads each finished conversation's outcome from Prove's store through Prove's own
package. When the server cannot import `poisson_prove`, no conversation reads as finished, and
`not_measured` would send the person to a smoke that cannot help. So a live plan of any kind but
`smoke` says what is wrong first: not ready, `tool_missing`, `names` the package, and one command
that installs Prove at the lab's floor in the installer's form.
"""

from __future__ import annotations

import re
from importlib import metadata
from typing import Any

import pytest

import f11_support as s
import pp_support as pp
from f11_system import CUSTOMER_MODEL

SENTENCE = "Prove cannot be read where the lab runs, so no finished conversation can be measured."


def floor() -> str:
    for line in metadata.requires("poisson-labs") or []:
        found = re.match(r"poisson-prove\s*>=\s*([0-9][^,;\s]*)", line)
        if found:
            return found.group(1)
    raise AssertionError("the lab names no floor for poisson-prove")


def is_tool_missing(plan: dict) -> None:
    assert plan["ready"] is False and plan["not_ready"] is not None, plan
    assert plan["not_ready"] == {"reason": "tool_missing", "sentence": SENTENCE, "next": s.install_command(f"poisson-prove>={floor()}"),
                                 "names": ["poisson-prove"]}, plan["not_ready"]


def test_a_measured_plan_made_with_prove_hidden_says_tool_missing_and_starts_nothing(pair: Any) -> None:
    pp.smoke(pair, pp.A, pp.B)
    assert pair.planned(kind="baseline")["ready"] is True
    sweeps, calls = len(pair.sweeps(dry=False)), pair.provider.count()
    pair.hide_prove()
    plan = pair.planned(kind="baseline")
    is_tool_missing(plan)
    pair.start(plan["name"]).must_be_error(409, "refused", "not_ready")
    assert len(pair.sweeps(dry=False)) == sweeps and pair.provider.count() == calls


def test_tool_missing_comes_before_not_measured(pair: Any) -> None:
    """With nothing measured and Prove hidden, the plan names Prove, not the smoke."""
    pp.is_not_measured(pair.planned(kind="baseline"), [pp.A, pp.B])
    pair.hide_prove()
    is_tool_missing(pair.planned(kind="baseline"))


def test_a_smoke_is_not_held_back_by_it(pair: Any) -> None:
    """A smoke is exempt from the measure, so Prove's package is not needed to plan one."""
    pair.hide_prove()
    plan = pair.planned(kind="smoke", scenarios=[pp.A])
    assert plan["ready"] is True, plan["not_ready"]


@pytest.mark.parametrize("kind", ["compare", "experiment"])
def test_a_later_kind_says_it_too(pair: Any, kind: str) -> None:
    pp.smoke(pair, pp.A, pp.B)
    pair.baseline()
    arm = {"kind": "model", "model": CUSTOMER_MODEL}
    pp.smoke(pair, pp.A, pp.B, arm=arm)
    body = {"kind": kind, "arms": {"b": arm}, "max_mde": "0.10"} if kind == "experiment" else {"kind": kind, "arm": arm}
    assert pair.planned(**body)["ready"] is True
    pair.hide_prove()
    is_tool_missing(pair.planned(**body))


def test_the_plan_a_person_reads_says_the_sentence_and_the_command(pair: Any) -> None:
    """`poisson approve NAME` on such a plan reads `not ready`, says the sentence once and shows
    the install command the plan holds."""
    from test_pp_words import approve

    pair.hide_prove()
    plan = pair.planned(kind="baseline")
    is_tool_missing(plan)
    shown = approve(pair, plan["name"])
    assert "not ready" in shown and shown.count(SENTENCE) == 1, shown[-2000:]
    assert plan["not_ready"]["next"] in shown, shown[-2000:]
