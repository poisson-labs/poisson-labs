"""The chat's repo step: its question, and the way back to it.

In a folder with no `poisson.toml` the chat's first run ends on the repo step: "1 Use the demo
repo", "2 Use this repo". The step asks its question in a line of its own, and the chat asks it
again each time it opens in such a folder, so the demo repo can be reached after the first run.
"""

from __future__ import annotations

from typing import Any

import pytest

import kd_support as s

USE_THIS = "2 Use this repo"


def text() -> Any:
    return s.lab("poisson_labs.chat._text")


def asked(term: Any, seconds: float = 90.0) -> list[str]:
    """The chat taken to the repo step: the screen's lines from the first choice on."""
    assert s.to_the_repo_choice(term, seconds), term.text[-1500:]
    assert term.until(text().REPO_QUESTION[:40], 20), f"the repo step asks no question:\n{term.text[-1200:]}"
    lines = [line.strip() for line in term.text.splitlines() if line.strip()]
    at = max(i for i, line in enumerate(lines) if line.startswith(s.USE_THE_DEMO))
    return lines[at:]


@pytest.mark.chat
def test_the_first_runs_repo_step_asks_its_question(world: Any) -> None:
    """The first run's last step prints its two choices and then, on a line of its own, the
    question: what to type, and when it is asked again."""
    question = text().REPO_QUESTION
    assert "1 or 2" in question and "asked again" in question and "poisson.toml" in question, question
    term = world.terminal(cwd=world.work, first_run=True)
    try:
        lines = asked(term)
        assert lines[1] == USE_THIS, lines[:4]
        assert " ".join(lines[2:]).startswith(question), lines[2:6]
        term.type("/exit")
    finally:
        assert term.end(60) == 0


@pytest.mark.chat
def test_a_later_opening_in_a_folder_with_no_setup_file_asks_again_and_1_lays_the_demo_down(world: Any, fixture_demo: Any) -> None:
    """A first run that skipped the repo step is not the last chance: opened again in a folder
    with no `poisson.toml`, the chat shows the two choices and the question again, with no
    model step and no keys step, and `1` lays the demo repo down there."""
    name = fixture_demo.manifest["system"]
    first = world.terminal(cwd=world.work, first_run=True)
    try:
        asked(first)
        first.type("/exit")
    finally:
        assert first.end(60) == 0
    assert not (world.work / name).exists()
    later = world.terminal(cwd=world.work)
    try:
        lines = asked(later, 60)
        assert lines[1] == USE_THIS, lines[:4]
        assert "setup 1 of 3" not in later.text and "setup 2 of 3" not in later.text, "a later opening repeats the whole first run"
        at = later.type("1")
        assert later.until(text().REPO_DEMO_AT.format(folder="")[:20], 120, after=at), later.text[-2000:]
        assert later.until(s.RUN_IT, 240, after=at), later.text[-2500:]
        later.type("n")
        later.type("/exit")
    finally:
        later.end(60)
    assert (world.work / name / "poisson.toml").is_file() and (world.work / name / ".poisson" / "lab" / "demo.json").is_file()


@pytest.mark.chat
def test_a_folder_that_holds_a_setup_file_is_not_asked(world: Any) -> None:
    """In a folder that holds a `poisson.toml` the chat opens on that system and asks no repo
    question, on a first run or after."""
    world.lay()
    term = world.terminal(cwd=world.folder)
    try:
        assert term.until(world.folder.name, 60), term.text[-1200:]
        term.type("/exit")
    finally:
        assert term.end(60) == 0
    assert s.USE_THE_DEMO not in term.text and "Type 1 or 2" not in term.text, term.text[-1200:]
