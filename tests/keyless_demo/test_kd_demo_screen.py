"""`poisson demo`, what the screen may and may not hold (KD.58 to KD.61).

The width, the detection-limit sentence and the time are held on the demo wheel this environment
has installed, the real recording, replayed under the installed Prove. The home folder and the
user name are held on a fixture demo run under a made-up user.
"""

from __future__ import annotations

import re
from typing import Any

import pytest

import kd_demo as kd

stages = kd.make_fixture()

#: What the command's output never holds: a detection limit's figure, a q or p value, or a
#: verdict on how sure the result is.
FORBIDDEN = {
    "a figure in points": re.compile(r"\d\s*(percentage\s+)?points?\b", re.I),
    "the word points": re.compile(r"\bpoints\b", re.I),
    "a q or p value": re.compile(r"(?<![\w/])[qp]\s*(=|<|>|of)\s*0?\.\d|\b[qp]-value\b", re.I),
    "a How sure verdict": re.compile(r"How sure:\s*\w+", re.I),
    "the limit sentence": re.compile(r"catches a change of|could not have seen a change smaller than", re.I),
    "what the design was let through at": re.compile(r"let through at", re.I),
    "a plan's catch line": re.compile(r"could catch a change of", re.I),
    "money that is not $0": re.compile(r"\$0\.\d|\$[1-9]"),
}


def forbidden_in(text: str) -> list[str]:
    return [f"{what}: {found.group(0)!r}" for what, pattern in FORBIDDEN.items() for found in [pattern.search(text)] if found]


# ================================================================ KD.58

def test_kd_58_at_92_columns_no_line_is_wider_than_92_on_the_real_recording(real_ran: Any) -> None:
    """KD.58: on the real recording, at a terminal 92 columns wide, nothing the command drew is
    wider than 92 characters: no line, and no state of a line it redrew."""
    real_ran.ok()
    wide = [(n, line) for n, line in kd.widths(real_ran.raw.decode("utf-8", "replace")) if n > kd.COLUMNS]
    assert wide == [], wide[:5]
    assert max(n for n, _ in kd.widths(real_ran.text)) > 80, "the screen is laid out for 92 columns"


def test_kd_58_on_a_fixture_with_long_lines_nothing_is_wider_than_92(story_ran: Any) -> None:
    """KD.58: the same on the story demo, whose edit's lines, opening messages and goals are
    longer than the column."""
    story_ran.ok()
    wide = [(n, line) for n, line in kd.widths(story_ran.raw.decode("utf-8", "replace")) if n > kd.COLUMNS]
    assert wide == [], wide[:5]


def test_kd_58_with_no_terminal_no_line_holds_a_carriage_return_or_an_escape_code(stages: Any, story_demo: Any) -> None:
    """KD.58: with its output not a terminal the command prints plain lines: no carriage return
    and no escape code, and a run's progress is one line when the run ends."""
    stage = stages(story_demo)
    done = stage.piped()
    assert done.code == 0, done.text[-2500:]
    assert "\r" not in done.out and "\x1b" not in done.out, [line for line in done.out.splitlines() if "\r" in line or "\x1b" in line][:3]
    shown = kd.Shown(done.out)
    for step in (3, 5):
        assert len([line for line in shown.steps[step] if re.search(r"\d+ of \d+ conversations", line)]) == 1, shown.step(step)
    assert [n for n, _ in kd.widths(done.out) if n > kd.COLUMNS] == []


# ================================================================ KD.59

def test_kd_59_no_line_holds_the_home_folder_or_the_user_name(story_ran: Any) -> None:
    """KD.59: run in a folder inside the home of a made-up user, the command prints the demo's
    folder from the folder it was run in (`./<system>`), gives its address at `localhost`, and
    prints neither the home folder's path nor the user's name anywhere."""
    shown, stage = story_ran.ok().shown, story_ran.stage
    system = kd.Told(stage.demo).system
    assert str(stage.home) in str(stage.folder()), "the stage runs the command inside the made-up user's home"
    assert kd.USER not in story_ran.text and str(stage.home) not in story_ran.text
    assert str(stage.cwd) not in story_ran.text and "/Users/" not in story_ran.text and "/home/" not in story_ran.text
    assert any(line.strip() == f"./{system}" for line in shown.steps[1]), shown.step(1)
    assert "127.0.0.1" not in story_ran.text and shown.address()[0].startswith("http://localhost:")


def test_kd_59_with_no_terminal_it_is_the_same(stages: Any, story_demo: Any) -> None:
    """KD.59 with no terminal: the closing's `poisson up` hand-off and the folder are printed
    without the home folder or the user's name."""
    stage = stages(story_demo)
    done = stage.piped()
    assert done.code == 0, done.text[-2500:]
    assert kd.USER not in done.text and str(stage.home) not in done.text, [line for line in done.text.splitlines() if kd.USER in line][:3]


# ================================================================ KD.60

def test_kd_60_the_real_recordings_screen_holds_no_figure_and_says_a_small_change_can_be_missed(real_ran: Any) -> None:
    """KD.60: on the real recording the output holds no figure of a detection limit, no
    "points", no q or p value and no "How sure: <word>" line; requests that ran came out with
    no verdict, so "A run this size can miss a small one." is printed; the one line naming
    "How sure" says where it is; and money is `$0`."""
    shown = real_ran.ok().shown
    assert forbidden_in(real_ran.text) == []
    assert kd.SMALL_ONE in shown.flat(6), shown.step(6)
    assert shown.flat().count(kd.HOW_SURE_IS_AT) == 1 and kd.HOW_SURE_IS_AT in shown.flat(6), shown.step(6)
    assert shown.flat().count("How sure") == kd.HOW_SURE_IS_AT.count("How sure"), [line for line in shown.lines if "How sure" in line]
    assert "$0" in " ".join(shown.opening) and "$0.0" not in real_ran.text


@pytest.mark.parametrize("which", ["story_ran", "better_ran"])
def test_kd_60_on_the_fixtures_the_same_holds(which: str, request: pytest.FixtureRequest) -> None:
    """KD.60 on the fixture demos: on each, some request that ran has no verdict of worse or
    better, so the sentence is printed, with the count of those requests from the comparison's
    document; and nothing forbidden is on the screen."""
    ran = request.getfixturevalue(which).ok()
    told = kd.Told(ran.stage.demo)
    system = ran.shown.address()[2]
    name = ran.stage.items(f"/systems/{kd.q(system)}/comparisons")[0]["name"]
    cells = ran.stage.get(f"/comparisons/{kd.q(name)}")["prove"]["by_event"][told.success]["cells"]
    unchanged = [cell for cell in cells if cell["verdict"] not in ("worse", "safer")]
    assert unchanged, "the fixture has requests that came out with no verdict"
    assert forbidden_in(ran.text) == []
    assert f"The other {len(unchanged)} requests showed no significant change. {kd.SMALL_ONE}" in ran.shown.flat(6), ran.shown.step(6)
    assert kd.HOW_SURE_IS_AT in ran.shown.flat(6) and ran.shown.flat().count("How sure") == kd.HOW_SURE_IS_AT.count("How sure")


# ================================================================ KD.61

def test_kd_61_the_real_recording_runs_from_first_line_to_exit_in_under_120_seconds(real_ran: Any) -> None:
    """KD.61: with `--no-open`, on the real recording, the command takes under 120 seconds from
    its start to its exit. (The screen says "a minute or two".)"""
    real_ran.ok()
    assert real_ran.seconds < 120, f"poisson demo --no-open took {real_ran.seconds:.0f} seconds"
    assert "Six steps, a minute or two." in " ".join(real_ran.shown.opening)
