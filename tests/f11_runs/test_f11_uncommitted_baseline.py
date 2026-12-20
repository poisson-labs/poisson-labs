"""A baseline of a working tree with uncommitted edits says so before it starts, and the same
code is not compared with itself.

A person edits their agent, asks whether the change made it worse, and is told there is no
baseline. The baseline they then plan runs the edited tree. Its plan names the uncommitted files
and says how to take the baseline on the last commit; the approve screen and the coding agent's
plan answer say it too. A comparison planned while the working tree is still the code the
baseline ran is not ready when the baseline ran uncommitted edits that are still all the working tree holds: the
two runs would be of the same code, and the verdict would say those edits changed nothing. A tree
with no edits is still compared with its own baseline: no change is the true answer there.
"""

from __future__ import annotations

from typing import Any

ONE = ["order-status"]
NEW_PROMPT = "You are the support agent, as changed in the working tree."
OTHER_PROMPT = "You are the support agent, changed once more."
START = "It runs your working tree, which has uncommitted changes in "


def edit(world: Any, prompt: str = NEW_PROMPT) -> list[str]:
    """An edit of the agent left uncommitted; the tracked files that then differ from HEAD."""
    world.relay(commit=False, app={"prompt": prompt})
    return [line[3:] for line in world.git("status", "--porcelain", "--untracked-files=no").splitlines() if line.strip()]


def edit_lines(plan: dict) -> list[str]:
    return [said for said in plan.get("says") or [] if said.startswith(START)]


def test_a_baseline_plan_on_a_clean_tree_says_nothing_of_edits(world: Any) -> None:
    assert world.git("status", "--porcelain", "--untracked-files=no").strip() == ""
    assert edit_lines(world.planned(kind="baseline", scenarios=ONE)) == []


def test_a_baseline_plan_names_the_uncommitted_files(world: Any) -> None:
    changed = edit(world)
    assert changed, "the edit changed no tracked file"
    plan = world.planned(kind="baseline", scenarios=ONE)
    said = edit_lines(plan)
    assert len(said) == 1, plan.get("says")
    assert f"{len(changed)} file" in said[0] and all(path in said[0] for path in changed), said[0]
    assert "part of the baseline" in said[0] and "last commit" in said[0]
    assert plan["ready"] is True, plan["not_ready"]
    # Only a baseline says it: a smoke is never read for a change.
    assert edit_lines(world.planned(kind="smoke", scenarios=ONE)) == []


def test_the_approve_screen_and_the_plan_tool_say_the_edits(world: Any) -> None:
    from poisson_labs import mcp_plan, setup_cli

    changed = edit(world)
    plan = world.planned(kind="baseline", scenarios=ONE)
    shown = [line for line in setup_cli.plan_lines(plan) if line.strip().startswith("edits")]
    assert len(shown) == 1 and all(path in shown[0] for path in changed), setup_cli.plan_lines(plan)
    told = [one for one in mcp_plan.plan_sentences(plan) if "uncommitted" in one]
    assert len(told) == 1 and f"{len(changed)} file" in told[0], mcp_plan.plan_sentences(plan)
    assert not any(path in told[0] for path in changed), "the tool's sentence holds a file's name"
    clean = dict(plan, says=[said for said in plan["says"] if not said.startswith(START)])
    assert not any(line.strip().startswith("edits") for line in setup_cli.plan_lines(clean))
    assert not any("uncommitted" in one for one in mcp_plan.plan_sentences(clean))


def test_many_uncommitted_files_are_named_up_to_eight_and_then_counted() -> None:
    from poisson_labs.server import _runs as runs

    line = runs.uncommitted_line("".join(f"agent/part_{n}.py\n" for n in range(11)))
    assert line is not None and "11 files" in line and "agent/part_7.py and 3 more" in line and "part_8" not in line
    assert runs.uncommitted_line("") is None and runs.uncommitted_line(None) is None
    assert "1 file:" in (runs.uncommitted_line("agent/app.py\n") or "")


def test_the_same_edited_tree_is_not_compared_with_its_own_baseline(world: Any) -> None:
    """The order a person takes: edit, then a first baseline, then a comparison. The comparison
    is not ready and starts nothing; once the code changes it is planned as before."""
    edit(world)
    world.baseline(scenarios=ONE)
    plan = world.planned(kind="compare", scenarios=ONE)
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "same_code", plan["not_ready"]
    assert "same code" in plan["not_ready"]["sentence"] and "last commit" in plan["not_ready"]["sentence"]
    world.start(plan["name"]).must_be_error(409, "refused", "not_ready")
    edit(world, OTHER_PROMPT)
    again = world.planned(kind="compare", scenarios=ONE)
    assert (again["not_ready"] or {}).get("reason") != "same_code", again["not_ready"]


def test_a_tree_with_no_edits_is_still_compared_with_its_own_baseline(world: Any) -> None:
    """A baseline of a clean tree holds no edit of the person's: comparing the same clean tree
    with it measures no change and says so, as before."""
    world.baseline(scenarios=ONE)
    plan = world.planned(kind="compare", scenarios=ONE)
    assert (plan["not_ready"] or {}).get("reason") != "same_code" and plan["ready"] is True, plan["not_ready"]


def test_edits_committed_after_the_baseline_ran_them_are_no_longer_held(world: Any) -> None:
    """The hold is for the tree as the baseline ran it. Once the commit moves, the lab no longer
    knows the two are the same, and plans the comparison."""
    edit(world)
    world.baseline(scenarios=ONE)
    assert world.planned(kind="compare", scenarios=ONE)["not_ready"]["reason"] == "same_code"
    world.commit("the change")
    assert (world.planned(kind="compare", scenarios=ONE)["not_ready"] or {}).get("reason") != "same_code"


def test_another_model_on_the_same_code_is_still_compared(world: Any) -> None:
    """A side that is another model, or a commit, is a change of its own: the hold is only for
    the working tree against the baseline of that same tree."""
    edit(world)
    world.baseline(scenarios=ONE)
    for arm in ({"kind": "model", "model": "gpt-4.1-mini"}, {"kind": "ref", "ref": "main"}):
        plan = world.planned(kind="compare", arm=arm, scenarios=ONE)
        assert (plan["not_ready"] or {}).get("reason") != "same_code", (arm, plan["not_ready"])
