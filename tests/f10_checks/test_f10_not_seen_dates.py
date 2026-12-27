"""What a pull request's check says of the scenarios recorded runs did not show reaching it: how
many, in how many recorded conversations, and on which days. And which scenarios it runs under
each value of the workflow file's `POISSON_SCENARIOS`, `all` in a file written now.

The same stand-ins as `test_f10_run.py`: a real git clone, a stand-in GitHub and local server.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

import f10_backend as b
import f10_support as s
import f10_text as t

pytestmark = pytest.mark.run
ALL = list(b.SCENARIOS)
#: Each of the five not seen has its own count and days; the three reached began before them all,
#: ended after them all and have the most runs.
RUNS = {**{name: 500 for name in ALL[:3]}, ALL[3]: 30, ALL[4]: 31, ALL[5]: 32, ALL[6]: 33, ALL[7]: 34}
DAYS = {**{name: ("2026-10-02", "2026-11-20") for name in ALL[:3]}, ALL[3]: ("2026-11-05", "2026-11-09"), ALL[4]: ("2026-11-04", "2026-11-06"),
        ALL[5]: ("2026-11-06", "2026-11-12"), ALL[6]: ("2026-11-07", "2026-11-08"), ALL[7]: ("2026-11-05", "2026-11-07")}
NOT_SEEN = (160, "2026-11-04", "2026-11-12")


def flat(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def last(done: s.Done) -> tuple[str, str]:
    status = done.last(s.CONTEXT)
    return status["state"], status["description"]


def covered(body: dict[str, Any]) -> list[str]:
    return sorted(ALL if body.get("scenarios") is None else body["scenarios"])


# ---------------------------------------------------------------- the status when nothing was run

def test_the_status_of_a_check_that_ran_nothing_has_the_count_and_the_days(scene: s.Scene) -> None:
    scene.lay(dict.fromkeys(ALL, "not_seen"), runs=RUNS, days=DAYS)
    done = scene.run()
    assert last(done) == ("success", t.none_seen(1660, "2026-10-02", "2026-11-20"))
    assert [one["state"] for one in done.statuses] == ["pending", "success"] and done.code == 0
    assert scene.planned == [] and scene.started == []
    assert "reaches no scenario" not in done.out + done.summary + " ".join(one["description"] for one in done.statuses)


def test_a_single_day_is_said_once(scene: s.Scene) -> None:
    scene.lay(dict.fromkeys(ALL, "not_seen"), days=dict.fromkeys(ALL, ("2026-11-15", "2026-11-15")))
    assert last(scene.run()) == ("success", "not run: no scenario was seen to reach this pull request, in 312 conversations, 2026-11-15. Nothing was spent.")


def test_the_longest_status_is_whole_and_inside_githubs_limit(scene: s.Scene) -> None:
    """9,999,999 conversations and two dates: nothing is cut, the sentence on spending included."""
    runs = {**dict.fromkeys(ALL, 1_000_000), ALL[0]: 2_999_999}
    assert sum(runs.values()) == 9_999_999
    scene.lay(dict.fromkeys(ALL, "not_seen"), runs=runs, days=dict.fromkeys(ALL, ("2025-12-10", "2026-11-15")))
    state, said = last(scene.run())
    assert said == ("not run: no scenario was seen to reach this pull request, in 9,999,999 conversations, 2025-12-10 to 2026-11-15. "
                    "Nothing was spent.")
    assert state == "success" and len(said) == 130 <= t.LIMIT == 140


# ---------------------------------------------------------------- the summary

@pytest.mark.parametrize("setting", ["reached", "all"])
def test_the_summary_says_when_the_conversations_of_the_scenarios_not_seen_were(scenes: Any, setting: str) -> None:
    """Under either value the answer's own line has the figures of the five not seen, and none of
    the three reached. Only the smaller check left them out, and says so once above their table."""
    scene = scenes(workflow=s.workflow_text(scenarios=setting))
    scene.lay(s.REACHED_3, runs=RUNS, days=DAYS)
    if setting == "all":
        scene.verdict("worse", False, scenarios=ALL)
    said = flat(scene.run().summary)
    assert said.count("5 scenarios were not seen to reach this change, in 160 conversations recorded 2026-11-04 to 2026-11-12. That is what those "
                      "runs showed, and they may be of older code.") == 1, said
    assert said.count(t.left_out(5, *NOT_SEEN)) == (1 if setting == "reached" else 0)
    if setting == "reached":
        assert said.index(t.left_out(5, *NOT_SEEN)) < said.index("| scenario not run |"), "the line is not above its table"
    else:
        assert "left out" not in said and "scenario not run" not in said and "were not run" not in said


def test_the_summary_of_one_scenario_left_out_is_in_the_singular(scene: s.Scene) -> None:
    scene.lay({**dict.fromkeys(ALL, "reached"), ALL[4]: "not_seen"}, runs=RUNS, days=DAYS)
    said = flat(scene.run().summary)
    assert said.count("1 scenario is left out, by this workflow's setting. It was not seen to reach this pull request, in 31 conversations "
                      "recorded 2026-11-04 to 2026-11-06. Those runs may be of older code.") == 1, said


# ---------------------------------------------------------------- the workflow file's setting

def test_a_file_written_now_checks_every_scenario(scenes: Any, tmp_path: Path) -> None:
    """The file `poisson github setup` writes, laid on `main` as it was written."""
    repo = s.checkout_for_setup(tmp_path / "setup")
    s.setup(repo)
    written = (repo / t.WORKFLOW_PATH).read_text(encoding="utf-8")
    assert t.settings_of(written)["POISSON_SCENARIOS"] == ["all"]
    scene = scenes(workflow=written)
    scene.lay(s.REACHED_3)
    done = scene.run()
    assert len(scene.planned) == 1 and covered(scene.planned[0]) == sorted(ALL) and len(scene.started) == 1
    assert "not run" not in last(done)[1]


@pytest.mark.parametrize(("setting", "wanted"), [("reached", ALL[:4]), ("all", ALL)])
def test_a_file_that_is_there_keeps_what_it_says(scenes: Any, setting: str, wanted: list[str]) -> None:
    """`reached` runs what the pull request reaches and what is not known, and `all` runs every
    scenario. A file that says either is followed."""
    scene = scenes(workflow=s.workflow_text(scenarios=setting))
    scene.lay({**s.REACHED_3, ALL[3]: "unknown"}, days=DAYS)
    done = scene.run()
    assert covered(scene.planned[0]) == sorted(wanted) and last(done)[0] == "failure"
    assert last(done)[1].endswith("; 4 not run") is (setting == "reached")
    assert (t.left_out(4, 156, "2026-11-04", "2026-11-12") in flat(done.summary)) is (setting == "reached")


@pytest.mark.parametrize("setting", ["reached", "all"])
def test_the_cap_of_the_file_holds_under_each_value(scenes: Any, setting: str) -> None:
    scene = scenes(workflow=s.workflow_text(scenarios=setting, cap="1.75"))
    scene.backend.estimate = "1.76"
    done = scene.run()
    assert [body["cap_usd"] for body in scene.planned] == ["1.75"]
    assert last(done) == ("pending", t.note("over_cap", estimate="1.76", cap="1.75"))
    assert scene.started == [], "a plan over the file's cap was started"
    scene = scenes(workflow=s.workflow_text(scenarios=setting, cap="1.75"))
    scene.backend.estimate = "1.75"
    done = scene.run()
    assert len(scene.started) == 1 and last(done)[0] == "failure"
    # The day a scenario was last seen is not a reason to spend: both values print the same count.
    assert flat(done.summary).count("5 scenarios were not seen to reach this change, in 195 conversations recorded 2026-11-03 to 2026-11-15.") == 1
