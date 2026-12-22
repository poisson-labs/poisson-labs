"""The throwaway demo, `poisson demo --work FOLDER`: its last step points at nothing that is gone.

With `--work` no browser is opened, no address is printed, and the folder and its lab home are
removed as the command ends. So step 6 names no page "below" and no `/stats` in the chat, which
would have no folder to ask about; it says how to get both.
"""

from __future__ import annotations

from typing import Any

import kd_demo as kd
import kd_support as s

stages = kd.make_fixture()


def test_with_work_step_6_points_at_no_page_and_says_how_to_get_one(stages: Any, story_demo: Any) -> None:
    """With `--work`, step 6 holds the verdict and the counts as any run's does, and its last
    line names no page below and no `/stats`: it names the command that keeps the folder and
    opens the page. No address is printed anywhere. (The runs here keep no text of a reply, so
    no pair is quoted, and the line that would send the reader to the page for one is absent.)"""
    stage = stages(story_demo)
    work = stage.tmp / "work"
    code, shown = stage.run("--work", str(work))
    assert code == 0 and sorted(shown.steps) == [1, 2, 3, 4, 5, 6], shown.text[-2500:]
    six = shown.flat(6)
    assert "WORSE" in six and "resolved 10 of 10 before the edit, 0 of 10 after" in six, six
    assert "page below" not in shown.text and "/stats" not in shown.text and kd.HOW_SURE_IS_AT not in shown.text, six
    assert kd.READ_ONE_BELOW not in shown.text and "http://" not in shown.text
    assert "How sure this is, in numbers:" in six and "`poisson demo` without --work" in six, six
    assert s.REMOVED in shown.text


def test_without_work_step_6_names_the_page_below(stages: Any, story_demo: Any) -> None:
    """The run that keeps its folder still ends step 6 with the page below and `/stats`."""
    stage = stages(story_demo)
    code, shown = stage.run("--no-open")
    assert code == 0 and kd.HOW_SURE_IS_AT in shown.flat(6), shown.text[-2500:]


def test_the_kept_record_of_the_screen_times_each_of_the_six_steps(real_ran: Any, record_property: Any) -> None:
    """A run that reached its closing keeps, in its folder, the lines it printed and when each
    of the six steps began and ended. The seconds each step took on the real recording are
    filed with the run's results (`demo_step_seconds`), beside the whole run's."""
    import json

    system = real_ran.ok().shown.address()[2]
    record = json.loads((real_ran.stage.cwd / system / ".poisson" / "lab" / "demo-screen.json").read_text(encoding="utf-8"))
    steps = record["steps"]
    assert [one["step"] for one in steps] == [1, 2, 3, 4, 5, 6], steps
    assert all(one["ended"] >= one["began"] for one in steps), steps
    assert all(after["began"] >= before["ended"] for before, after in zip(steps, steps[1:], strict=False)), steps
    assert record["columns"] == kd.COLUMNS and len(record["lines"]) > 60
    record_property("demo_step_seconds", " ".join(f"{one['step']}:{one['ended'] - one['began']:.1f}" for one in steps))
    record_property("demo_seconds", f"{real_ran.seconds:.1f}")
