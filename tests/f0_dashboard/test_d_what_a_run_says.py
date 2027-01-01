"""What a finished job says beside its result is on the page of its run, in the job's own words: that a
rule on a tool could not be read, and of a first run how each customer's conversations ended, with the
limit on turns where one was stopped at it."""

from __future__ import annotations

from typing import Any

import d_support as d
import pytest
import test_d_experiment_result as experiments
from d_support import ROUTES, S, Dash, Standin

from poisson_labs import _scored

UNREAD = _scored.unread(["refund_payment"])
STOPPED = _scored.AT_THE_LIMIT.format(turns="8 turns")
EACH = ["refund-simple  resolved", f"order-status  escalated, {STOPPED}"]


def lines(page: Any, piece: str) -> list[str]:
    return [d.text_of(one) for one in page.query_selector_all(f'[data-piece="{piece}"]')]


def done(standin: Standin, kind: str, name: str, **result: Any) -> None:
    """The job of a run on this machine, with this in its result."""
    standin.one["GET", f"/jobs/{name}"] = 200, {"schema": "poisson.api.job/1", "name": name, "system": S, "status": "done", "kind": kind,
                                                "result": {"kind": "run", "name": name, **result}}


def smoke(standin: Standin) -> str:
    return str(next(one for one in standin.lists[f"/systems/{S}/runs"]["items"] if one["role"] == "smoke")["name"])


def test_a_first_runs_page_says_how_each_customers_conversation_ended(dash: Dash, standin: Standin) -> None:
    name = smoke(standin)
    done(standin, "smoke", name, each=EACH, rule_unread=UNREAD)
    page = dash.open(d.run_route(name), ready="P4")
    assert [d.text_of(one) for one in page.query_selector_all('[data-piece="each"] li')] == [d.words(one) for one in EACH]
    assert lines(page, "rule-unread") == [UNREAD]


def test_a_first_run_with_nothing_more_to_say_says_nothing(dash: Dash, standin: Standin) -> None:
    name = smoke(standin)
    done(standin, "smoke", name)
    page = dash.open(d.run_route(name), ready="P4")
    assert lines(page, "each") == lines(page, "rule-unread") == []


@pytest.mark.parametrize("which", ["P5", "P2"])
def test_a_full_runs_and_a_changes_page_say_that_a_rule_could_not_be_read(dash: Dash, standin: Standin, which: str) -> None:
    kind, name = {"P5": ("baseline", d.BASE), "P2": ("compare", d.SWAP)}[which]
    assert lines(dash.open(ROUTES[which], ready=which), "rule-unread") == []
    done(standin, kind, name, rule_unread=UNREAD)
    assert lines(dash.open(ROUTES[which], ready=which), "rule-unread") == [UNREAD]


def test_an_experiments_page_says_that_a_rule_could_not_be_read(dash: Dash, standin: Standin) -> None:
    experiments.experiment(standin)
    standin.get(f"/jobs/{experiments.NAME}")["result"]["rule_unread"] = UNREAD
    page = dash.open(d.run_route(experiments.NAME), ready="P4")
    assert lines(page, "rule-unread") == [UNREAD]


def test_a_fix_checks_page_says_that_a_rule_could_not_be_read(dash: Dash, standin: Standin) -> None:
    plan = experiments.planned(standin, "fix", f"{S}-fix-9")
    d.job_for(standin, plan, "done", result={"kind": "fix", "name": plan["name"], "rule_unread": UNREAD})
    page = dash.open(d.run_route(plan["name"]), ready="P4")
    assert lines(page, "rule-unread") == [UNREAD]
