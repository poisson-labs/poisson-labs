"""The pages read the declared success outcome, whatever its name, and by the same rule as the
words layer: Prove's panel whose `kind` is `success`, never the first event Prove lists.
"""

from __future__ import annotations

import copy
from typing import Any

import pytest

import d_support as d
from d_support import ROUTES, SWAP, Dash, Standin

NAMES = ("resolved", "completed", "order_placed")


def relay(standin: Standin, success: str) -> None:
    """The model swap's `diff/1` as the lab's runs give it: `app_error` first, with limits of its
    own, then the declared success."""
    def visit(record: dict) -> None:
        prove = record.get("prove")
        if not isinstance(prove, dict):
            return
        held = copy.deepcopy(next(iter(prove["by_event"].values())))
        held.update(event=success, kind="success", max_mde=0.375, max_mde_unchanged=0.375)
        failure = copy.deepcopy(held)
        failure.update(event="app_error", kind="failure", max_mde=0.0625, max_mde_unchanged=0.0625)
        for cell in failure["cells"]:
            cell.update(verdict="unchanged", mde_fall=0.0625, mde_rise=0.0625)
        for cell in held["cells"]:
            cell.update(mde_fall=0.375, mde_rise=0.5)
        prove.update(events=["app_error", success], by_event={"app_error": failure, success: held})

    d.everywhere(standin, SWAP, visit)


@pytest.mark.parametrize("success", NAMES)
def test_the_changes_page_gives_the_declared_successes_limit(dash: Dash, standin: Standin, success: str) -> None:
    relay(standin, success)
    page = dash.open(ROUTES["P1"], ready="P1")
    shown = d.text_of(page.locator("main"))
    assert "37.5 points" in shown and "6.25 points" not in shown, shown[:600]


@pytest.mark.parametrize("success", NAMES)
def test_the_baseline_and_scenario_pages_give_the_declared_successes_limits(dash: Dash, standin: Standin, success: str) -> None:
    relay(standin, success)
    page = dash.open(ROUTES["P5"], ready="P5")
    assert "37.5 points" in d.text_of(page.locator(f'main [data-row="{d.SCENARIO}"]'))
    page = dash.open(ROUTES["P7"], ready="P7")
    assert d.text_of(d.fact(page, "fall")).endswith("37.5 points")


def panels(*kinds: tuple[str, Any]) -> dict[str, Any]:
    return {"events": [name for name, _ in kinds],
            "by_event": {name: ({"event": name, "cells": []} if kind == "absent" else {"event": name, "kind": kind, "cells": []}) for name, kind in kinds}}


DOCUMENTS = {
    "resolved declared": panels(("app_error", "failure"), ("timeout", "failure"), ("resolved", "success")),
    "completed declared": panels(("app_error", "failure"), ("timeout", "failure"), ("completed", "success")),
    "made-up name declared": panels(("app_error", "failure"), ("order_placed", "success")),
    "resolved a failure, completed declared": panels(("resolved", "failure"), ("completed", "success")),
    "two declared": panels(("app_error", "failure"), ("completed", "success"), ("resolved", "success")),
    "none declared": panels(("app_error", "failure"), ("timeout", "failure"), ("refused", "failure")),
    "none declared, resolved a failure": panels(("app_error", "failure"), ("resolved", "failure")),
    "only app_error": panels(("app_error", "failure")),
    "resolved with no kind": panels(("app_error", None), ("resolved", None)),
    "no kinds at all": panels(("app_error", "absent"), ("escalated", "absent"), ("resolved", "absent")),
    "events in another order": {**panels(("completed", "failure"), ("timeout", "failure")), "events": ["timeout", "completed"]},
    "names that begin with an underscore": panels(("_late", "failure"), ("_done", "success")),
    "an underscore, none declared": panels(("app_error", "failure"), ("_late", "failure")),
    "a key Prove does not list": {**panels(("_note", "success"), ("timeout", "failure")), "events": ["timeout"]},
    "no events": {"events": [], "by_event": {}},
    "no panels": {},
}


def test_the_page_and_the_words_layer_pick_the_same_outcome(dash: Dash) -> None:
    from poisson_labs import words

    page = dash.open(ROUTES["P1"], ready="P1")
    for name, prove in DOCUMENTS.items():
        for held in (prove, {**prove, **({"by_event": {k: {**v, "n_unchanged_without_limit": 0} for k, v in prove["by_event"].items()}} if prove else {})}):
            picked = page.evaluate("(prove) => [PL.eventOf(prove), PL.successEvent(prove)]", held)
            assert picked == [words.event_of(held)[0], words.success_of(held)], name


def test_a_word_from_another_outcome_says_which(dash: Dash, standin: Standin) -> None:
    """The success held and `app_error` rose: the change's table gives Prove's word and the outcome
    it is about, for the counts beside it are the success's."""
    relay(standin, "completed")

    def worse(record: dict) -> None:
        if isinstance(record.get("prove"), dict):
            for event, word in (("completed", "unchanged"), ("app_error", "worse")):
                for cell in record["prove"]["by_event"][event]["cells"]:
                    cell["verdict"] = word

    d.everywhere(standin, SWAP, worse)
    page = dash.open(ROUTES["P2"], ready="P2")
    row = page.locator(f'main tr[data-row="{d.SCENARIO}"]').first
    assert "worse on app_error" in " ".join(d.text_of(row).split()), d.text_of(row)


@pytest.mark.parametrize("success", NAMES)
@pytest.mark.parametrize("word", ["safer", "unchanged", "worse"])
def test_a_scenario_that_got_worse_on_another_outcome_says_so(dash: Dash, standin: Standin, success: str, word: str) -> None:
    """`app_error` rose in every scenario. Whatever the success did, each table that gives the
    scenario's word says what got worse; a scenario that is worse already says it once."""
    relay(standin, success)

    def both(record: dict) -> None:
        if isinstance(record.get("prove"), dict):
            for event, held in ((success, word), ("app_error", "worse")):
                for cell in record["prove"]["by_event"][event]["cells"]:
                    cell["verdict"] = held

    d.everywhere(standin, SWAP, both)
    expected = {"safer": ("safer", ", worse on app_error"), "unchanged": ("worse on app_error", ""), "worse": ("worse", "")}[word]
    for name, row in (("P2", f'main tr[data-row="{d.SCENARIO}"]'), ("P6", f'main tr[data-row="{d.SCENARIO}"]'), ("P7", "main tr")):
        page = dash.open(ROUTES[name], ready=name)
        told = [" ".join(d.text_of(one).split()) for one in page.locator(row).filter(has=page.locator(".badge")).all()]
        told = [one for one in told if "".join(expected).replace(" ,", ",") in one]
        assert told, f"{name} does not say {expected}: {d.text_of(page.locator('main'))[:900]}"
        assert all(one.count("app_error") == (0 if word == "worse" else 1) for one in told), told
