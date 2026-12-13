"""A plan whose capture package is not installed is not ready, and says what to install.

A setup's `[capture] instrument` names an instrumentor, and Prove records the agent's steps
through it. An instrumentor is installed when a distribution provides an entry point of that
name in the group `opentelemetry_instrumentor`. When one the setup names is not installed where
the server runs, a run would be paid for and would record no step of the agent, so the plan
says so before anything is started: it is not ready, `capture_missing`, with the missing names
as data and one command that installs the packages that provide them.

The worlds here find the instrumentor `openai` in the stand-in capture package beside the
loader's stand-ins. `installed` sets what this process finds in that group, and nothing else.
"""

from __future__ import annotations

import json
from decimal import Decimal
from importlib import metadata
from typing import Any

import pytest

import f11_support as s
import pp_support as pp
from test_pp_plan import C1, with_key, without_key
from test_pp_words import approve

GROUP = "opentelemetry_instrumentor"
SENTENCE = ("The capture package for [capture] instrument in poisson.toml is not installed here, "
            "so the run would record no step of the agent.")
#: The package that provides each instrumentor, at the version the lab's framework table pins.
OPENAI = "openinference-instrumentation-openai==0.1.61"
CREWAI = "openinference-instrumentation-crewai==1.1.18"
LANGCHAIN = "openinference-instrumentation-langchain==0.1.76"
OWN = "my_own_instrumentor"


class _Point:
    def __init__(self, name: str) -> None:
        self.name = name


def installed(monkeypatch: pytest.MonkeyPatch, *names: str) -> None:
    """The instrumentors this process finds, by entry-point name. Every other group is read as
    it is."""
    real = metadata.entry_points

    def entry_points(**selected: Any) -> Any:
        if selected.get("group") != GROUP:
            return real(**selected)
        return [_Point(name) for name in names]

    monkeypatch.setattr(metadata, "entry_points", entry_points)


def capture_table(instrument: list[str], packages: list[str] | None = None) -> dict[str, Any]:
    """The system options that write this `[capture]` table into the setup file."""
    if packages is None:
        return {"instrument": instrument}
    return {"drop": ("capture",),
            "extra": f"\n[capture]\ninstrument = {json.dumps(instrument)}\npackages = {json.dumps(packages)}\n"}


def is_capture_missing(plan: dict, names: list[str], command: str | None) -> None:
    assert plan["ready"] is False and plan["not_ready"] is not None, plan
    assert plan["not_ready"] == {"reason": "capture_missing", "sentence": SENTENCE, "next": command, "names": names}, plan["not_ready"]


def test_with_the_instrument_installed_the_plan_is_ready_and_without_it_not(pair: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """The same smoke, planned twice. With the setup's instrumentor found it is ready. With none
    found it is made, not ready, `capture_missing`: the name is data, the sentence holds no
    name, and the next step is the one install command. It still carries Prove's dry run, and
    starting it is refused before anything is run or paid for."""
    ready = pair.planned(kind="smoke", scenarios=[pp.A])
    assert ready["ready"] is True, ready["not_ready"]
    installed(monkeypatch)
    plan = pair.planned(kind="smoke", scenarios=[pp.A])
    is_capture_missing(plan, ["openai"], s.install_command(OPENAI))
    assert "openai" not in plan["not_ready"]["sentence"]
    assert plan["sweep"] is not None and plan["episodes"] == ready["episodes"]
    assert plan["sweep"]["plan"]["rollouts"] == ready["sweep"]["plan"]["rollouts"]
    pair.start(plan["name"]).must_be_error(409, "refused", "not_ready")
    assert not pair.sweeps(dry=False) and pair.provider.count() == 0
    assert not (pair.job_folder(plan["name"]) / "job.json").is_file()


def test_capture_missing_comes_after_not_measured_and_before_a_missing_key(pair: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """A live plan that is not measured says `not_measured` first. Measured, with no capture and
    no key, it says `capture_missing`, and carries its estimate as a plan with no key does. With
    the capture installed and still no key it says `key_missing`."""
    installed(monkeypatch)
    pp.is_not_measured(pair.planned(kind="baseline"), [pp.A, pp.B])
    installed(monkeypatch, "openai")
    pp.smoke(pair, pp.A, pp.B)
    installed(monkeypatch)
    without_key(pair)
    plan = pair.planned(kind="baseline")
    is_capture_missing(plan, ["openai"], s.install_command(OPENAI))
    assert Decimal(plan["estimate_usd"]) == C1 * 3 * 4 and plan["measure"]["unmeasured"] == []
    installed(monkeypatch, "openai")
    keyless = pair.planned(kind="baseline")
    assert keyless["ready"] is False and keyless["not_ready"]["reason"] == "key_missing", keyless["not_ready"]
    with_key(pair)
    installed(monkeypatch)
    is_capture_missing(pair.planned(kind="baseline"), ["openai"], s.install_command(OPENAI))


def test_a_plan_that_replays_recorded_replies_is_refused_the_same(pair: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """A replay calls no model, and its capture records the agent's steps all the same: with the
    instrumentor not installed a replay plan is not ready, `capture_missing`."""
    pp.smoke(pair, pp.A)
    pair.baseline(scenarios=[pp.A])
    _, recorded = pair.compare(scenarios=[pp.A], record=True)
    assert recorded["status"] == "done", pair.log(recorded["name"])
    body = {"kind": "compare", "arm": {"kind": "replay"}, "recording": recorded["name"], "scenarios": [pp.A]}
    ready = pair.planned(**body)
    assert ready["ready"] is True, ready["not_ready"]
    installed(monkeypatch)
    is_capture_missing(pair.planned(**body), ["openai"], s.install_command(OPENAI))


@pytest.mark.parametrize("instrument, packages, found, names, requirements", [
    (["langchain"], None, (), ["langchain"], [LANGCHAIN]),
    (["openai"], ["openinference-instrumentation-openai==0.1.50"], (), ["openai"], ["openinference-instrumentation-openai==0.1.50"]),
    (["crewai", "openai"], None, (), ["crewai", "openai"], [CREWAI, OPENAI]),
    (["crewai", "openai"], None, ("openai",), ["crewai"], [CREWAI]),
    ([OWN], ["my-capture==1.2.3", "my-other==4.5"], (), [OWN], ["my-capture==1.2.3", "my-other==4.5"]),
], ids=["the table's pin", "the setup's own pin for that package", "two missing, one command", "only the missing one",
        "a name the table does not know, the setup's packages whole"])
def test_the_command_names_each_missing_package_exactly(worlds: Any, monkeypatch: pytest.MonkeyPatch, instrument: list[str],
                                                        packages: list[str] | None, found: tuple[str, ...], names: list[str],
                                                        requirements: list[str]) -> None:
    """The requirement for a missing instrumentor is the setup's own (`[capture] packages`) when
    it names that package, the framework table's pin otherwise, and the setup's packages whole
    for a name the table does not know. One command names them all, and `names` holds only the
    instrumentors that are missing."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A), **capture_table(instrument, packages)})
    installed(monkeypatch, *found)
    plan = world.planned(kind="smoke")
    is_capture_missing(plan, names, s.install_command(*requirements))
    world.start(plan["name"]).must_be_error(409, "refused", "not_ready")
    assert not world.sweeps(dry=False)


def test_a_name_the_table_does_not_know_with_no_packages_gets_no_made_up_command(worlds: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """With nothing to install named anywhere, the plan is still not ready and its next step is
    `null`: no requirement is made up."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A), **capture_table([OWN])})
    installed(monkeypatch)
    is_capture_missing(world.planned(kind="smoke"), [OWN], None)


def test_the_plan_a_person_reads_says_the_sentence_once_and_the_command(pair: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """`poisson approve NAME` on such a plan reads `not ready`, says the one sentence once and
    shows the install command the plan holds. Showing it starts nothing."""
    installed(monkeypatch)
    plan = pair.planned(kind="smoke", scenarios=[pp.A])
    is_capture_missing(plan, ["openai"], s.install_command(OPENAI))
    shown = approve(pair, plan["name"])
    assert "not ready" in shown, shown[-2000:]
    assert shown.count(SENTENCE) == 1, shown[-2000:]
    assert plan["not_ready"]["next"] in shown, shown[-2000:]
    assert not pair.sweeps(dry=False) and pair.provider.count() == 0
