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
