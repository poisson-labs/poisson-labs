"""The demo recording reads a scenario's `files` patterns by the one rule every other reader does.

A planted change may not touch a file a scenario declares as its own. Which files those are is
`poisson_labs.scenario_files`' to say: a pattern is anchored at the setup file's folder, so one
with no `/` matches there and in no folder below; `*` stays inside one path segment; a pattern
ending in `/` covers everything under that folder. The recording had a matcher of its own, by
`.gitignore`'s convention, in which a bare name matched a file of that name in any folder.
"""

from __future__ import annotations

from typing import Any

import pytest

pytestmark = pytest.mark.git

SCENARIO = 'id = "refund_request"\n'


def support() -> Any:
    import dr_support

    return dr_support


def declaring(*patterns: str) -> Any:
    def declare(text: str) -> str:
        assert text.count(SCENARIO) == 1
        listed = ", ".join(f'"{one}"' for one in patterns)
        return text.replace(SCENARIO, SCENARIO + f"files = [{listed}]\n", 1)

    return declare


def planned(worlds: Any, *patterns: str) -> tuple[Any, dict]:
    """The fixture's own planted change, to `prompts/refunds.md`, planned on a setup whose one
    scenario declares these patterns."""
    world = worlds(setup_edit=declaring(*patterns))
    plan = world.planned_recording()
    assert not (plan["ready"] is False and plan["not_ready"]["reason"] == "setup_invalid"), plan["not_ready"]
    return world, plan


def refused(plan: dict) -> bool:
    return plan["ready"] is False and plan["not_ready"]["reason"] == "patch_refused"


@pytest.mark.parametrize("pattern", ["refunds.md", "*.md", "refund?.md", "[r]efunds.md"])
def test_dr_a_pattern_with_no_slash_does_not_reach_into_a_subfolder(worlds: Any, pattern: str) -> None:
    """`prompts/refunds.md` is not a scenario's file for a pattern that names a file beside the
    setup file: the planted change is taken."""
    dr = support()
    assert dr.PATCH_FILE == "prompts/refunds.md"
    _, plan = planned(worlds, pattern)
    assert not refused(plan), f"{pattern} matched {dr.PATCH_FILE}: {plan['not_ready']}"
    assert plan["ready"] is True, plan["not_ready"]
    assert plan[dr.KIND]["file"] == dr.PATCH_FILE


@pytest.mark.parametrize("pattern", ["prompts/refunds.md", "prompts/*.md", "**/refunds.md", "prompts/", "**", "prompts/[a-r]efunds.md"])
def test_dr_a_pattern_that_does_match_refuses_the_planted_change(worlds: Any, pattern: str) -> None:
    dr = support()
    _, plan = planned(worlds, pattern)
    assert refused(plan), f"{pattern} did not match {dr.PATCH_FILE}: ready {plan['ready']}, {plan['not_ready']}"


def test_dr_a_star_stays_inside_one_segment(worlds: Any) -> None:
    dr = support()
    _, plan = planned(worlds, "*/*/refunds.md", "*refunds.md")
    assert not refused(plan), plan["not_ready"]


def test_dr_the_recording_keeps_no_matcher_of_its_own() -> None:
    """One rule, in one module: the recording's trees module holds no pattern matching."""
    dr = support()
    import importlib

    trees = importlib.import_module("poisson_labs.demo_recording._trees")
    source = open(trees.__file__, encoding="utf-8").read()
    assert "fnmatch" not in source and not hasattr(trees, "matches")
    assert "scenario_files" in source
