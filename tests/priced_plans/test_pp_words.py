"""PP.30: the words a priced plan is said in.

The plan block a person reads (`poisson approve NAME`) gains a `measured` row; the `plan` tool's
cost sentence says when the conversations were measured; a plan that is not measured says so in
one fixed sentence, with the smoke as its next step. No sentence holds a scenario's id, a
model's name or a job's name: those are data, in rows and lists.
"""

from __future__ import annotations

import re
import subprocess
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterator

import pytest

import f11_support as s
import f11_system as system
import pp_support as pp

for _folder in ("f6_mcp", "f6_plan"):
    _path = str(Path(__file__).resolve().parents[1] / _folder)
    if _path not in sys.path:
        sys.path.append(_path)

MEASURED_ROW = re.compile(r"^\s*measured\s+costliest of (\d+) conversations, on (\d{4}-\d\d-\d\d); prices of (\d{4}-\d\d-\d\d)\s*$", re.M)
CALLS_ROW = re.compile(r"^\s*calls\s+\S.*$", re.M)
SMOKE_NEXT = re.compile(r"^\s*(?:next\s+)?smoke\s+one conversation of each scenario not measured, then plan again\s*$", re.M)
MEASURED = "Estimated at {estimate} from conversations measured on {date}, capped at {cap}."
NOT_PRICED = "Not priced: Prove gave no estimate for this run. Capped at {cap}."
OVER = "The estimate $2.40 is above the cap $2.00. Nothing was started."
BLOCK = {"usd_per_rollout": "0.0125", "conversations": 7,
         "scenarios": [{"scenario": "refund-simple", "conversations": 4, "costliest_usd": "0.0125"},
                       {"scenario": "order-status", "conversations": 3, "costliest_usd": "0.004"}],
         "costliest": {"job": "cs-agents-smoke-4", "side": "new", "scenario": "refund-simple", "seed": 11, "at": "2026-12-04T19:22:05Z",
                       "commit": "c" * 40, "cost_usd": "0.0125"},
         "oldest_at": "2026-12-01T08:00:00Z", "prices_version": "0.1.0a1", "unmeasured": []}
UNMEASURED = {"usd_per_rollout": None, "conversations": 3,
              "scenarios": [{"scenario": "refund-simple", "conversations": 0, "costliest_usd": None},
                            {"scenario": "order-status", "conversations": 3, "costliest_usd": "0.004"}],
              "costliest": None, "oldest_at": "2026-12-01T08:00:00Z", "prices_version": "0.1.0a1", "unmeasured": ["refund-simple"]}
BASIS = "measured: costliest of 7 conversations, 2026-12-04, commit ccccccc, job cs-agents-smoke-4; prices of table 0.1.0a1"


def approve(world: Any, plan: str) -> str:
    """What `poisson approve NAME` prints with its input not a terminal: the plan, and nothing
    started. The command finds the server as a person's shell does, from a lab home that names
    its address."""
    from f0_support import TEST_INSTALL
    from f6p_support import write_home

    home = world.tmp / "client-home"
    write_home(home, world.backend.address, world.backend.token, install=TEST_INSTALL)
    (world.tmp / "user-home").mkdir(exist_ok=True)
    env = {**world.backend.environment(), "POISSON_LAB_HOME": str(home), "HOME": str(world.tmp / "user-home")}
    done = subprocess.run([sys.executable, "-m", "poisson_labs", "approve", plan], cwd=str(world.folder), env=env,
                          capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
    return done.stdout + done.stderr


def names_of(world: Any) -> list[str]:
    return [pp.A, pp.B, system.MODEL, system.CUSTOMER_MODEL, *pp.started_jobs(world)]


# ---------------------------------------------------------------- the plan block

def test_pp_30_the_plan_block_gains_the_measured_row(pair: Any) -> None:
    """PP.30: a measured plan's block has the row `measured  costliest of {n} conversations, on
    {date}; prices of {as_of}`: the count and the date are the measure's, `{as_of}` the date of
    the price row the costliest line was priced at. Where the block has a `calls` row the
    `measured` row is the next line. The row holds no scenario, model or job name."""
    pp.smoke(pair, pp.A, pp.B)
    pair.baseline()
    plan = pair.planned(kind="compare")
    assert plan["ready"] is True, plan["not_ready"]
    shown = approve(pair, plan["name"])
    found = MEASURED_ROW.search(shown)
    assert found, shown[-2000:]
    assert int(found.group(1)) == plan["measure"]["conversations"] == 6
    assert found.group(2) == plan["measure"]["costliest"]["at"][:10]
    assert found.group(3) == str(s.price_row(system.MODEL)["as_of"])
    assert len(MEASURED_ROW.findall(shown)) == 1
    calls = CALLS_ROW.search(shown)
    if calls:
        assert shown[calls.end():].lstrip("\n").splitlines()[0] == found.group(0).strip("\n"), shown
    for name in names_of(pair):
        assert name not in found.group(0)
    assert pair.planned(kind="compare")["job"] is None and len(pair.sweeps(dry=False)) == 2, "showing a plan started something"


def test_pp_30_an_unmeasured_smoke_keeps_its_words_and_has_no_measured_row(pair: Any) -> None:
    """PP.30: a smoke with no measure reads "not priced" and has no `measured` row."""
    plan = pair.planned(kind="smoke", scenarios=[pp.A, pp.B])
    shown = approve(pair, plan["name"])
    assert not MEASURED_ROW.search(shown) and "measured" not in shown, shown[-2000:]
    assert "not priced" in shown and "$0" not in shown


@pytest.mark.parametrize("measured, u", [((), 2), ((pp.A,), 1)])
def test_pp_30_a_plan_that_is_not_measured_says_the_one_sentence_and_the_smoke_next(pair: Any, measured: tuple, u: int) -> None:
    """PP.30: the plan's own sentence is "Not priced: {u} of its {k} scenarios have no measured
    conversation on these models. A smoke of {u} conversations measures them first.", word for
    word. A person reads it under the word `not ready`, with the next row `smoke   one
    conversation of each scenario not measured, then plan again`. Neither holds a name."""
    if measured:
        pp.smoke(pair, *measured)
    plan = pair.planned(kind="baseline")
    sentence = pp.NOT_MEASURED.format(u=u, k=2)
    assert plan["not_ready"]["sentence"] == sentence
    shown = approve(pair, plan["name"])
    assert re.search(r"^\s*not ready\s+" + re.escape(sentence) + r"\s*$", shown, re.M), shown[-2000:]
    assert SMOKE_NEXT.search(shown), shown[-2000:]
    assert not MEASURED_ROW.search(shown)
    for name in names_of(pair):
        assert name not in sentence and name not in SMOKE_NEXT.search(shown).group(0)


# ---------------------------------------------------------------- the `plan` tool's sentences

@pytest.fixture
def lab(tmp_path: Path, monkeypatch: Any) -> Iterator[Any]:
    """A project whose lab home names a stand-in local server that answers O20 with the plan
    document a test gives it (`lab.backend.plan_spec`; its `more` are keys laid over the plan)."""
    import f6p_backend
    from f6p_support import Lab

    real = f6p_backend.plan_record

    def plan_record(**spec: Any) -> dict[str, Any]:
        more = spec.pop("more", {})
        return {**real(**spec), **more}

    monkeypatch.setattr(f6p_backend, "plan_record", plan_record)
    made = Lab(tmp_path / "lab")
    yield made
    made.close()


def planned(lab: Any, kind: str = "baseline", **spec: Any) -> Any:
    lab.backend.plan_spec = spec
    return lab.one("plan", {"kind": kind})


def sentences(doc: dict) -> list[str]:
    return [doc["answer"]["headline"], *[line["sentence"] for line in doc["answer"]["lines"]]]


def test_pp_30_the_plan_tool_says_when_a_measured_plan_was_measured(lab: Any) -> None:
    """PP.30: for a measured plan the tool's cost sentence is "Estimated at ${estimate} from
    conversations measured on {date}, capped at ${cap}.", and its `cost` object gains
    `measured_at`, the date the costliest conversation closed."""
    doc = planned(lab, estimate="1.50", cap="5.00", source=BASIS, more={"measure": BLOCK}).doc
    assert doc["result"] == "planned", doc.get("refusal")
    assert doc["cost"]["measured_at"] == "2026-12-04" and doc["cost"]["estimate_usd"] == "1.50"
    said = sentences(doc)
    assert MEASURED.format(estimate="$1.50", date="2026-12-04", cap="$5.00") in said, said
    for sentence in said:
        for name in ("refund-simple", "order-status", "cs-agents-smoke-4", "gpt-4.1"):
            assert name not in sentence, sentence


def test_pp_30_the_plan_tool_keeps_an_unmeasured_smokes_words(lab: Any) -> None:
    """PP.30: a smoke with no measure keeps "Not priced: Prove gave no estimate for this run.
    Capped at ${cap}.", and `measured_at` is null."""
    doc = planned(lab, kind="smoke", estimate=None, cap="5.00", more={"measure": UNMEASURED}).doc
    assert doc["result"] == "planned" and doc["cost"]["measured_at"] is None and doc["cost"]["estimate_usd"] is None
    assert NOT_PRICED.format(cap="$5.00") in sentences(doc)


def test_pp_30_the_plan_tool_keeps_its_words_for_recorded_replies(lab: Any) -> None:
    """PP.30: a plan on recorded replies carries no measure: its cost sentence names no date,
    and `measured_at` is null."""
    doc = planned(lab, kind="compare", estimate="0", cap="5.00", arm={"kind": "replay", "ref": None, "model": None},
                  more={"measure": None}).doc
    assert doc["cost"]["measured_at"] is None
    assert not [one for one in sentences(doc) if "measured on" in one]


def test_pp_30_the_plan_tool_says_a_not_measured_plan_and_still_its_size(lab: Any) -> None:
    """PP.30: a plan that is not measured is said as not ready with its own sentence, and its
    size and the smallest change it could catch are still said, as for a plan whose setup nobody
    accepted. No sentence holds a scenario's id; the scenarios are in `not_ready.names`."""
    sentence = pp.NOT_MEASURED.format(u=1, k=2)
    not_ready = {"reason": "not_measured", "sentence": sentence, "next": {"kind": "smoke", "scenarios": ["refund-simple"]},
                 "names": ["refund-simple"]}
    doc = planned(lab, estimate=None, cap="5.00", not_ready=not_ready, scenarios=("refund-simple", "order-status"),
                  more={"measure": UNMEASURED}).doc
    assert doc["result"] == "not_ready" and doc["not_ready"]["names"] == ["refund-simple"]
    said = sentences(doc)
    assert said[1] == sentence, said
    about = [line["about"] for line in doc["answer"]["lines"]]
    assert {"size", "limit"} <= set(about), about
    assert doc["cost"]["estimate_usd"] is None and doc["cost"]["measured_at"] is None
    for one in said:
        assert "refund-simple" not in one and "order-status" not in one, one


def test_pp_30_the_plan_tool_says_an_over_cap_plan_with_its_figures(lab: Any) -> None:
    """PP.30, PP.33: a plan over its cap is said as not ready with the over-the-cap line, and
    its size, its measured cost and the smallest change it could catch are still said."""
    not_ready = {"reason": "over_cap", "sentence": OVER, "next": "--cap", "names": None}
    doc = planned(lab, estimate="2.40", cap="2.00", source=BASIS, not_ready=not_ready, more={"measure": BLOCK}).doc
    assert doc["result"] == "not_ready"
    said = sentences(doc)
    assert said[1] == OVER, said
    assert MEASURED.format(estimate="$2.40", date="2026-12-04", cap="$2.00") in said, said
    assert {"size", "cost", "limit"} <= {line["about"] for line in doc["answer"]["lines"]}
    assert doc["cost"]["estimate_usd"] == "2.40" and Decimal(doc["cost"]["cap_usd"]) == 2
