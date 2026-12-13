"""A run listed as Prove 0.5.0 lists it is read from its rows and the lab's own records.

Prove 0.5.0's `runs --json` holds, for each run, `number`, `run_id`, `run_name`, `status`,
`backend`, `target_id`, `t_unit`, `rows`, `no_outcome`, `created_at` and `poisson_prove_version`,
and nothing else: no `captured_steps`, no `captured_text`, no `episodes`, no `cost_usd`. The
server must not read a run as "steps were not captured" because a key Prove never prints is
absent. What a run captured is what its stored rows hold; how many conversations it ran is
Prove's own `rows`; what it cost is the `cost.total_usd` of the `sweep/1` document its job kept.

`prove_0_5_runs.py`, beside this file, prints the frozen stand-in's runs in that shape.
"""

from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

from f0_support import Lab, q, run_to_end

import prove_0_5_runs

HERE = Path(__file__).resolve().parent


def as_prove_0_5(lab: Lab) -> None:
    """List this lab's runs as Prove 0.5.0 does."""
    command = lab.tools.bin / "poisson-prove"
    command.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{HERE / "prove_0_5_runs.py"}" "$@"\n', encoding="utf-8")
    command.chmod(0o755)


def listed(lab: Lab) -> dict[str, dict]:
    return {run["name"]: run for run in lab.api.items(f"/systems/{lab.s}/runs")}


def test_every_run_is_served_with_proves_entry_whole_and_only_its_keys(labs: Any) -> None:
    """The stand-in is what it says: each run's `prove` is an entry of exactly Prove 0.5.0's keys."""
    lab = labs()
    as_prove_0_5(lab)
    runs = listed(lab)
    assert len(runs) == len(lab.fx.runs)
    for run in runs.values():
        assert tuple(run["prove"]) == prove_0_5_runs.ENTRY_KEYS, run["prove"]


def test_a_run_whose_rows_hold_spans_is_captured(labs: Any) -> None:
    """A run whose rows hold stored spans is served `captured.steps: true`, and one
    whose spans hold text `captured.text: true`, with nothing in Prove's entry saying so."""
    lab = labs()
    as_prove_0_5(lab)
    name = lab.fx.captured_run["name"]
    stored = lab.stored(lab.fx.captured_run["tool_id"])
    assert any((row["meta"] or {}).get("trace", {}).get("spans") for row in stored), "the fixture's captured run holds no span"
    for run in (listed(lab)[name], lab.api.get(f"/runs/{q(name)}").must_be(200).json):
        assert run["captured"] == {"steps": True, "text": True}, run["captured"]


def test_where_is_answered_for_a_run_whose_rows_hold_spans(labs: Any) -> None:
    """`GET /runs/{run}/where` on such a run is not the not-captured answer: the steps
    are the server's counts of the run's rows."""
    lab = labs()
    as_prove_0_5(lab)
    where = lab.api.get(f"/runs/{q(lab.fx.captured_run['name'])}/where").must_be(200).json
    assert where["captured"] is True and where["setting"] is None, (where["captured"], where["setting"])
    assert where["steps"], "a captured run with no step counts"


def test_the_text_of_a_run_whose_spans_hold_text_is_served(labs: Any) -> None:
    lab = labs()
    as_prove_0_5(lab)
    name = lab.fx.captured_run["name"]
    row = lab.rows(name)[0]
    content = lab.api.get(f"/runs/{q(name)}/rows/{q(row['id'])}/content", headers={"X-Poisson-Content": "yes"}).must_be(200).json
    assert content["captured"] is True and content["setting"] is None, (content["captured"], content["setting"])


def test_a_run_whose_rows_hold_no_span_is_still_not_captured(labs: Any) -> None:
    """The other side: rows with no stored trace are said as not captured, with the setting."""
    lab = labs()
    as_prove_0_5(lab)
    name = lab.fx.uncaptured_run["name"]
    assert listed(lab)[name]["captured"] == {"steps": False, "text": False}
    where = lab.api.get(f"/runs/{q(name)}/where").must_be(200).json
    assert (where["captured"], where["where"], where["steps"]) == (False, None, None)
    assert where["setting"] == "[capture] instrument"


def test_a_run_whose_spans_hold_no_text_has_steps_and_no_text(labs: Any) -> None:
    """Steps and text are read apart: a run a job of this lab makes on the stand-in stores spans
    with no text, and is served `{steps: true, text: false}`."""
    lab = labs()
    as_prove_0_5(lab)
    p, job = run_to_end(lab.api, lab.fx)
    assert job["status"] == "done"
    made = [r for r in listed(lab).values() if (r["started"] or {}).get("plan") == p["name"]]
    assert made and all(r["captured"] == {"steps": True, "text": False} for r in made), [r["captured"] for r in made]


def test_a_runs_conversations_are_proves_rows(labs: Any) -> None:
    """`episodes` is the count Prove 0.5.0 prints as `rows`."""
    lab = labs()
    as_prove_0_5(lab)
    for run in listed(lab).values():
        assert isinstance(run["prove"]["rows"], int)
        assert run["episodes"] == run["prove"]["rows"], (run["name"], run["episodes"], run["prove"]["rows"])


def test_a_runs_cost_is_its_jobs_spend(labs: Any) -> None:
    """`cost_usd` of a run a job of this lab made is the job's `progress.spent_usd`, the
    gateway's tally, never Prove's printed total (F0.41); `null` for a run no job of this lab
    made."""
    lab = labs()
    as_prove_0_5(lab)
    before = set(listed(lab))
    p, job = run_to_end(lab.api, lab.fx)
    assert job["status"] == "done"
    runs = listed(lab)
    made = [r for r in runs.values() if (r["started"] or {}).get("plan") == p["name"]]
    spent = Decimal(lab.api.get(f"/jobs/{q(job['name'])}").must_be(200).json["progress"]["spent_usd"])
    assert made and all(isinstance(r["cost_usd"], str) and Decimal(r["cost_usd"]) == spent for r in made), [r["cost_usd"] for r in made]
    comparison = lab.api.get(f"/comparisons/{q(job['name'])}").must_be(200).json
    assert Decimal(comparison["tested"]["cost_usd"]) == spent and comparison["tested"]["conversations"] == made[-1]["episodes"]
    # The fixture's baseline job keeps Prove's finished `sweep/1` for its run; no other fixture run has one.
    kept = lab.fx.baseline["name"]
    baseline = lab.api.get(f"/jobs/{q(kept)}").must_be(200).json
    figure = baseline["progress"].get("spent_usd")
    assert runs[kept]["cost_usd"] == figure or (figure is not None and Decimal(runs[kept]["cost_usd"]) == Decimal(figure)), \
        (runs[kept]["cost_usd"], figure)
    others = before - {kept}
    assert others and all(runs[name]["cost_usd"] is None for name in others), {name: runs[name]["cost_usd"] for name in others}
