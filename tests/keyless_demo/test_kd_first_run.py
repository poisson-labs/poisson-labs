"""The chat's first run on the demo, from "1 Use the demo repo" to the dashboard: the demo is
laid down, its setup file's four decisions are shown with where each is read from, the plan for
one conversation is asked once, `y` runs it on the recorded replies, the chat says what the run
resolved, and the dashboard is opened once through a one-time code the chat never prints."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

import kd_support as s

RUN_IT = "Run it? [y/N]"
TITLES = ("how the system is called", "the scenarios", "what counts as not resolved", "the spending cap")
CITE = re.compile(r"(?<![\w./-])([\w-][\w./-]*\.[A-Za-z]\w*):(\d+)\b")
VERDICT_WORD = re.compile(r"\b(worse|better|mixed|unchanged|too small to tell)\b")


def _browser(tmp_path: Path) -> tuple[Path, Path]:
    """A stand-in browser: a program that notes the address it is given and opens nothing."""
    log, program = tmp_path / "opened.log", tmp_path / "browser.sh"
    program.write_text(f"#!/bin/sh\nprintf '%s\\n' \"$1\" >> '{log}'\n", encoding="utf-8")
    program.chmod(0o755)
    return program, log


@pytest.mark.chat
def test_kd_the_first_run_goes_from_the_demo_to_its_review_its_plan_and_the_dashboard(world: Any, fixture_demo: Any, tmp_path: Path) -> None:
    s.lab(s.DEMO)
    name = fixture_demo.manifest["system"]
    program, log = _browser(tmp_path)
    term = world.terminal(cwd=world.work, first_run=True, BROWSER=str(program))
    try:
        assert s.to_the_repo_choice(term), term.text[-1500:]
        at = term.type("1")
        assert term.until(RUN_IT, 240, after=at), term.text[-3000:]
        asked = len(term.flat)
        jobs_before = [str(one.get("name")) for one in world.api.items("/jobs")]
        at_y = term.type("y")
        assert term.until(re.compile(rf"{re.escape(name)} resolved \d of 1 conversation\."), 600, after=at_y), term.text[-3000:]
        assert term.until("/changes", 60, after=at_y), term.text[-3000:]
        term.type("/exit")
    finally:
        code = term.end(60)
    shown, after = term.flat[at:asked], term.flat[at_y:]
    folder = world.work / name

    # the review: the four decisions, each read from a line of the demo's own files, and no question
    in_order = [shown.find(title) for title in TITLES]
    assert -1 not in in_order and in_order == sorted(in_order), f"the four decisions are not shown in order:\n{shown}"
    cites = [(file, int(line)) for file, line in CITE.findall(shown[: shown.find(" plan ")])]
    assert cites, shown        # the test demo is small: the cap's line at least; the shipped demo's four are held on a real install
    for file, line in cites:
        assert (folder / file).is_file() and 1 <= line <= len((folder / file).read_text(encoding="utf-8").splitlines()), (file, line)
    assert "# confirm" not in shown and "[a/s]" not in shown
    assert shown.count("[y/N]") == 1 and shown.rstrip().endswith(RUN_IT), "more than the plan's one question was asked"

    # the plan: one conversation, on recorded replies, at $0, under the cap
    assert re.search(r"(?<![\d.,])1 conversation\b(?!s)", shown), shown
    assert "It replays recorded replies: no key is used and no model is called." in shown
    assert re.search(r"\$0(?!\.?\d)", shown) and re.search(r"\bcap \$\d", shown), shown
    assert all("smoke" not in job for job in jobs_before), "a job was started before the y"

    # after the y: the count, no verdict, and the dashboard opened once with a code that is never printed
    assert VERDICT_WORD.search(after) is None, after
    opened = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
    assert len(opened) == 1, f"the browser was opened {len(opened)} times: {[o.split('?')[0] for o in opened]}"
    found = re.fullmatch(rf"(http://(?:localhost|127\.0\.0\.1):\d+/{re.escape(name)}/changes)\?code=(\S+)", opened[0])
    assert found is not None, opened[0].split("?")[0]
    plain, one_time = found.group(1), found.group(2)
    assert plain in after, after
    assert one_time not in term.text and "code=" not in term.text
    assert code == 0
