"""F4.6 to F4.9: the banner. The fish on the first run, with the name and the tools beside it;
when the fish is drawn and its one blink; the bars on every later launch; and the `first-run`
file."""

from __future__ import annotations

import json
import re
import time

import pytest
from f4_model import NO_MODEL_HOME, PULLING, STEP_LINES, STEP_QUESTION, STEP_STATE
from f4_screen import PLAIN, Screen
from f4_support import (
    BARS,
    COBALT,
    FIRST_RUN_SCHEMA,
    KEYS_HEADER,
    REPO_HEADER,
    SERVER_STARTED,
    SERVER_STAYS,
    SETUP_HEADER,
    SETUP_HEADERS,
    Box,
    Terminal,
    controls,
    cube,
    fish_at,
    fish_left,
    in_order,
    lab_version,
    mode_of,
    squeeze,
)

TRUE = {"COLORTERM": "truecolor"}
HALF_BLOCKS = set("▀▄█")


def first_run(box: Box, *, answer: str | None = "n", **how: object) -> Terminal:
    """Open the chat for the first time on a terminal and, unless told not to, answer the
    setup step and wait for the home prompt."""
    term = box.terminal(**how)  # type: ignore[arg-type]
    if answer is not None:
        term.wait_for("[y/N]")
        term.quiet()
        term.submit(answer)
        term.home()
    return term


def beside(term: Terminal, row: int, left: int) -> str:
    """What is written on a row to the right of the fish."""
    return term.screen.lines()[row][left + 16 :].strip()


def banner_text(term: Terminal) -> str:
    return "\n".join(term.screen.lines()[:5])


# --- F4.6 -----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "colours,env",
    [("truecolor", TRUE), ("truecolor", {"COLORTERM": "24bit", "TERM": "xterm"}), ("256", {}), ("256", {"TERM": "screen-256color"})],
    ids=["truecolor", "24bit", "xterm-256color", "screen-256color"],
)
def test_f4_6_on_first_run_the_banner_is_the_fish_cell_for_cell_in_its_colours(new: Box, colours: str, env: dict[str, str]) -> None:
    with first_run(new, env=env) as term:
        rows = term.screen.cells()
        left = fish_left(rows)
        assert left is not None
        assert fish_at(rows, left, colours) == "open", "the first five rows are not the fish:\n" + banner_text(term)


def test_f4_6_the_256_colours_are_the_nearest_of_the_colour_cube() -> None:
    assert [cube(rgb) for rgb in ((42, 77, 208), (91, 130, 246), (245, 244, 240), (18, 18, 18))] == [26, 69, 231, 16]


def test_f4_6_the_name_and_version_are_to_the_fishs_right_on_its_second_row(new: Box) -> None:
    with first_run(new, env=TRUE) as term:
        left = fish_left(term.screen.cells())
        assert left is not None
        assert beside(term, 1, left) == f"poisson labs  {lab_version()}"
        row = term.screen.cells()[1]
        text = "".join(cell.ch for cell in row)
        at = text.index("poisson labs")
        assert at >= left + 16
        assert all(cell.look.bold and cell.look.fg is None for cell in row[at : at + len("poisson labs")]), "the name is not bold"
        version = row[at + len("poisson labs  ") : at + len("poisson labs  ") + len(lab_version())]
        assert all(cell.look.dim and not cell.look.bold and cell.look.fg is None for cell in version), "the version is not dim"
        assert beside(term, 0, left) == "" and beside(term, 3, left) == "" and beside(term, 4, left) == ""


TOOL_SETS = [
    ({"prove": "0.5.0", "trace": "0.1.0"}, "prove 0.5.0 · trace 0.1.0"),
    ({"trace": "0.1.0", "prove": "0.5.0"}, "prove 0.5.0 · trace 0.1.0"),
    ({"tasks": "0.4.2"}, "tasks 0.4.2"),
    ({"break": "0.1.1"}, "break 0.1.1"),
    ({"break": "0.1.1", "tasks": "0.4.2", "trace": "0.2.0rc1", "prove": "0.6.0"}, "prove 0.6.0 · trace 0.2.0rc1 · tasks 0.4.2 · break 0.1.1"),
    ({"graph": "0.1.2"}, "graph 0.1.2"),
    ({"graph": "0.1.2", "prove": "0.6.0"}, "prove 0.6.0 · graph 0.1.2"),
]
ALL_FIVE = {"prove": "0.7.1", "trace": "0.5.1", "tasks": "0.4.6", "break": "0.3.4", "graph": "0.1.2"}
FIVE_LINE = "prove 0.7.1 · trace 0.5.1 · tasks 0.4.6 · break 0.3.4 · graph 0.1.2"


@pytest.mark.parametrize("installed,line", TOOL_SETS, ids=[line for _, line in TOOL_SETS])
def test_f4_6_the_tools_line_names_exactly_the_installed_tools_each_with_its_version(new: Box, installed: dict[str, str], line: str) -> None:
    new.tools(**installed)
    with first_run(new, env=TRUE) as term:
        left = fish_left(term.screen.cells())
        assert left is not None
        assert beside(term, 2, left) == line
        row = term.screen.cells()[2]
        at = "".join(cell.ch for cell in row).index(line)
        assert all(cell.look.dim for cell in row[at : at + len(line)] if cell.ch != " "), "the tools line is not dim"


def test_f4_6_the_tools_line_names_every_tool_doctor_reads(new: Box) -> None:
    """The banner keeps no list of its own: with every tool that `doctor` reads installed, the
    line names each of them, in `doctor --json`'s order."""
    from poisson_labs import _tools

    new.tools(**{name.removeprefix("poisson-"): f"0.{at}.0" for at, name in enumerate(_tools.TOOLS, 1)})
    line = new.script().lines[1]
    assert line.split(" · ") == [f"{name.removeprefix('poisson-')} 0.{at}.0" for at, name in enumerate(_tools.TOOLS, 1)]


@pytest.mark.parametrize("cols", [80, 120])
def test_f4_6_all_five_are_beside_the_fish_where_they_fit_and_whole_under_it_where_they_do_not(new: Box, cols: int) -> None:
    new.tools(**ALL_FIVE)
    with first_run(new, env=TRUE, cols=cols) as term:
        left = fish_left(term.screen.cells())
        assert left is not None
        if cols == 120:
            assert beside(term, 2, left) == FIVE_LINE
        else:
            assert beside(term, 2, left) == "" and term.screen.lines()[5].strip() == FIVE_LINE


def test_f4_6_with_no_tool_installed_the_tools_line_is_left_out(new: Box) -> None:
    with first_run(new, env=TRUE) as term:
        left = fish_left(term.screen.cells())
        assert left is not None
        assert beside(term, 2, left) == ""
        assert not re.search(r"\b(prove|trace|tasks|break|graph)\b", term.text()), "a tool that is not installed is named"


@pytest.mark.parametrize("how", ["script", "plain", "terminal"])
def test_f4_6_the_tools_line_is_under_the_name_without_the_fish_too(new: Box, how: str) -> None:
    new.tools(prove="0.5.0", tasks="0.4.2")
    if how == "script":
        lines = new.script().lines
    elif how == "plain":
        lines = new.plain("n").lines
    else:
        with first_run(new, env={"TERM": "xterm"}) as term:
            lines = term.screen.lines()
    assert lines[:2] == [f"poisson labs  {lab_version()}", "prove 0.5.0 · tasks 0.4.2"]


@pytest.mark.parametrize("how", ["script", "plain", "terminal"])
def test_f4_6_with_no_tool_installed_no_tools_line_without_the_fish_either(new: Box, how: str) -> None:
    if how == "script":
        text = new.script().out
    elif how == "plain":
        text = new.plain("n").out
    else:
        with first_run(new, env={"TERM": "xterm"}) as term:
            text = term.text()
    assert text.splitlines()[0] == f"poisson labs  {lab_version()}"
    assert not re.search(r"\b(prove|trace|tasks|break|graph)\b", text)


@pytest.mark.parametrize("how", ["terminal", "terminal, a setup file here", "plain", "script"])
def test_f4_6_the_first_run_says_the_sentence_the_server_and_three_steps_and_never_poisson_cloud(new: Box, how: str) -> None:
    """In a folder with no setup file the first run prints, under the banner and in this order,
    the one sentence of what Poisson does, the line that it started the local server, and the
    three setup steps, each header with its count. A folder that holds a setup file, and script
    mode, print none of it. No line names Poisson Cloud or signing in. It was
    `test_f4_6_nothing_of_a_later_stage_is_on_the_first_run`, which held the first run to one
    step with no sentence and no server."""
    new.tools(prove="0.5.0")
    if how == "plain":
        text = new.plain("n", "/help").out
    elif how == "script":
        text = new.script("/help").out
    else:
        if "setup file" in how:
            new.setup()
        with first_run(new, env=TRUE, answer=None if "setup file" in how else "n") as term:
            term.home()
            term.submit("/help")
            text = term.text()
    low, flat = text.lower(), squeeze(text)
    for never in ("poisson cloud", "sign in", "log in"):
        assert never not in low, f"the first run says {never!r}"
    if how in ("terminal", "plain"):
        started = SERVER_STARTED.search(flat)
        assert started is not None, "the first run does not say it started the local server:\n" + text
        # the server outlives the chat, and the line that says it started says so, and what stops it
        assert flat[started.end() :].lstrip(". ").startswith(SERVER_STAYS), flat[started.start() : started.end() + 120]
        in_order(flat, ["better or worse, and how sure the measurement is.", started.group(0), SETUP_HEADER, KEYS_HEADER, REPO_HEADER,
                        "1 Use the demo repo", "2 Use this repo", "this folder"])
        assert "your system" in flat and "your agent" not in flat
    else:
        for skipped in ("better or worse", "local server", "localhost", *SETUP_HEADERS, "Use the demo repo"):
            assert skipped not in text, f"a launch that is no first run says {skipped!r}"


# --- F4.7 -----------------------------------------------------------------------------------------

NO_FISH = {
    "fewer than 256 colours": {"env": {"TERM": "xterm"}},
    "a terminal named for 16 colours": {"env": {"TERM": "xterm-16color"}},
    "39 columns": {"env": TRUE, "cols": 39},
    "30 columns": {"env": TRUE, "cols": 30},
}
FISH_DRAWN = {
    "40 columns": {"env": TRUE, "cols": 40},
    "256 colours and 40 columns": {"env": {}, "cols": 40},
    "120 columns": {"env": TRUE, "cols": 120},
}


@pytest.mark.parametrize("why", list(FISH_DRAWN))
def test_f4_7_the_fish_is_drawn_with_256_colours_or_more_and_40_columns_or_more(new: Box, why: str) -> None:
    how = FISH_DRAWN[why]
    with first_run(new, **how) as term:
        rows = term.screen.cells()
        left = fish_left(rows)
        assert left is not None
        assert fish_at(rows, left, "truecolor" if how["env"] else "256") == "open", banner_text(term)


@pytest.mark.parametrize("why", list(NO_FISH))
def test_f4_7_otherwise_the_first_run_banner_is_the_name_and_tools_lines_as_plain_text(new: Box, why: str) -> None:
    new.tools(prove="0.5.0")
    with first_run(new, **NO_FISH[why]) as term:
        assert not HALF_BLOCKS & set(term.text()), "the fish was drawn:\n" + term.text()
        assert term.screen.lines()[:2] == [f"poisson labs  {lab_version()}", "prove 0.5.0"]
        for row in term.screen.cells()[:2]:
            assert all(cell.look == PLAIN for cell in row), "the name and tools lines are not plain text"
        assert SETUP_HEADER in term.text()


@pytest.mark.parametrize("env", [{"NO_COLOR": "1"}, {"TERM": "dumb"}], ids=str)
def test_f4_7_with_colour_not_allowed_there_is_no_fish(new: Box, env: dict[str, str]) -> None:
    with new.terminal(env={**TRUE, **env}) as term:
        term.wait_for("[y/N]")
        term.submit("n")
        term.quiet()
        assert b"\x1b" not in term.raw, "an escape sequence was written"
        assert not HALF_BLOCKS & set(term.text())
        assert term.screen.lines()[0] == f"poisson labs  {lab_version()}"
        term.leave()


def test_f4_7_the_fish_is_never_written_into_a_pipe(new: Box) -> None:
    plain = new.plain("n", env=TRUE)
    assert plain.code == 0, plain.said
    assert not HALF_BLOCKS & set(plain.out) and "\x1b" not in plain.out and controls(plain.out) == []
    assert plain.lines[0] == f"poisson labs  {lab_version()}"
    assert not (HALF_BLOCKS & set(new.script(env=TRUE).out))


class Watch:
    """What the fish looked like after each piece the chat wrote, and when the first row and
    the first line under the banner came."""

    def __init__(self, colours: str = "truecolor") -> None:
        self.colours = colours
        self.fish: list[tuple[float, str]] = []
        self.first_row: float | None = None
        self.next_line: float | None = None
        self.top: list[list[str]] = []

    def __call__(self, now: float, screen: Screen) -> None:
        rows = screen.cells()
        if self.first_row is None and any(not cell.blank for cell in rows[0]):
            self.first_row = now
        if self.next_line is None and len(rows) > 5 and any(not cell.blank for cell in rows[5]):
            self.next_line = now
        left = fish_left(rows)
        state = fish_at(rows, left, self.colours) if left is not None else None
        if state and (not self.fish or self.fish[-1][1] != state):
            self.fish.append((now, state))


def test_f4_7_on_a_terminal_the_fish_blinks_once(new: Box) -> None:
    watch = Watch()
    with new.terminal(env=TRUE) as term:
        term.watchers.append(watch)
        term.wait_for("[y/N]")
        term.submit("n")
        term.home()
        term.submit("/help")
        term.leave()
    assert [state for _, state in watch.fish] == ["open", "blinked", "open"], "it did not blink exactly once"
    closed = watch.fish[2][0] - watch.fish[1][0]
    assert 0.05 <= closed <= 0.6, f"its eyes were closed for {closed:.2f} s, not about 150 ms"


def test_f4_7_the_blink_comes_before_anything_under_the_banner(new: Box) -> None:
    watch = Watch()
    with new.terminal(env=TRUE) as term:
        term.watchers.append(watch)
        term.wait_for("[y/N]")
    assert watch.next_line is not None and len(watch.fish) == 3
    assert watch.fish[2][0] <= watch.next_line, "a line was printed under the banner before the blink ended"


def test_f4_7_the_next_line_follows_within_1_s_of_the_banners_first_row(new: Box) -> None:
    watch = Watch()
    with new.terminal(env=TRUE) as term:
        term.watchers.append(watch)
        term.wait_for("[y/N]")
    assert watch.first_row is not None and watch.next_line is not None
    waited = watch.next_line - watch.first_row
    assert waited <= 1.25, f"{waited:.2f} s passed between the banner's first row and the next line"


def test_f4_7_nothing_else_redraws(new: Box) -> None:
    """After the blink the banner is never drawn again, and neither is any answer."""
    watch = Watch()
    new.setup()
    with new.terminal(env=TRUE) as term:
        term.watchers.append(watch)
        term.home()
        top = [list(row) for row in term.screen.cells()[:5]]
        seen = len(watch.fish)
        for line in ("/help", "/doctor", "what does this reach", "/learn"):
            term.submit(line)
        term.type("/d")
        term.quiet()
        term.key("ctrl-c")
        term.quiet()
        assert term.leave() == 0
        assert len(watch.fish) == seen == 3, "the fish moved again"
        assert [list(row) for row in term.screen.cells()[:5]] == top, "the banner was drawn again"
        text = term.text()
        for once in ("the commands and the keys", "coding agents", "I have no model to read that with"):
            assert text.count(once) == 1, f"{once!r} was drawn {text.count(once)} times"


def test_f4_7_on_a_later_launch_nothing_blinks(box: Box) -> None:
    watch = Watch()
    with box.terminal(env=TRUE) as term:
        term.watchers.append(watch)
        term.home()
        first = "".join(cell.ch for cell in term.screen.cells()[0])
        term.submit("/help")
        assert term.leave() == 0
        assert watch.fish == [] and not HALF_BLOCKS - set(BARS) & set(term.text())
        assert "".join(cell.ch for cell in term.screen.cells()[0]) == first


# --- F4.8 -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("colours,env", [("truecolor", TRUE), ("256", {})], ids=["truecolor", "256 colours"])
def test_f4_8_on_a_later_launch_the_banner_is_the_bars_in_cobalt_and_the_name_line(box: Box, colours: str, env: dict[str, str]) -> None:
    with box.terminal(env=env) as term:
        term.home()
        lines = term.screen.lines()
        assert lines[0] == BARS
        assert lines[1] == f"poisson labs  {lab_version()}"
        want = ("rgb", *COBALT) if colours == "truecolor" else ("cube", cube(COBALT))
        bars = term.screen.cells()[0][: len(BARS)]
        assert all(cell.look.fg == want and cell.look.bg is None for cell in bars), "the bars are not cobalt"
        assert "▀" not in term.text() and not set(BARS) & set("".join(lines[1:])), "the fish was drawn on a later launch"
        assert term.leave() == 0


def test_f4_8_the_tools_line_follows_when_a_tool_is_installed(box: Box) -> None:
    box.tools(prove="0.5.0", trace="0.1.0")
    with box.terminal(env=TRUE) as term:
        term.home()
        assert term.screen.lines()[:3] == [BARS, f"poisson labs  {lab_version()}", "prove 0.5.0 · trace 0.1.0"]
    assert box.script().lines[:2] == [f"poisson labs  {lab_version()}", "prove 0.5.0 · trace 0.1.0"]


def test_f4_8_with_no_tool_installed_the_home_lines_follow_the_name(box: Box) -> None:
    with box.terminal(env=TRUE) as term:
        term.home()
        assert term.screen.lines()[2].startswith("this folder"), term.text()


@pytest.mark.parametrize("how", ["NO_COLOR", "TERM=dumb", "output a pipe", "a script", "a script, output a terminal"])
def test_f4_8_without_colour_the_bars_are_left_out(box: Box, how: str) -> None:
    if how == "output a pipe":
        text = box.plain(env=TRUE).out
    elif how.startswith("a script"):
        text = box.script(env=TRUE, on_a_terminal="terminal" in how).out
    else:
        env = {"NO_COLOR": "1"} if how == "NO_COLOR" else {"TERM": "dumb"}
        with box.terminal(env={**TRUE, **env}) as term:
            term.quiet()
            term.leave()
            text = term.text()
            assert b"\x1b" not in term.raw
    assert not set(BARS) & set(text), "the bars were written without colour"
    assert text.splitlines()[0] == f"poisson labs  {lab_version()}"


# --- F4.9 -----------------------------------------------------------------------------------------


def first_run_file(box: Box) -> dict[str, object]:
    file = box.state / "first-run"
    assert file.is_file(), "the first-run file was not written"
    assert mode_of(file) == 0o600 and mode_of(box.state) == 0o700
    return json.loads(file.read_text(encoding="utf-8"))


ANSWERS = {
    "n": (b"n\r", False),
    "Enter": (b"\r", False),
    "y": (b"y\r", True),
    "Y, which is not y": (b"Y\r", False),
    "yes, which is not y": (b"yes\r", False),
    "Esc": (b"\x1b", False),
    "Ctrl-C": (b"\x03", False),
    "Ctrl-D": (b"\x04", False),
}


@pytest.mark.parametrize("answer", list(ANSWERS))
def test_f4_9_the_first_run_file_is_written_after_the_setup_step_is_answered(new: Box, answer: str) -> None:
    keys, pulls = ANSWERS[answer]
    before = time.time()
    with new.terminal(env=TRUE) as term:
        term.wait_for("[y/N]")
        term.quiet()
        assert not (new.state / "first-run").exists(), "the file was written before the step was answered"
        term.send(keys)
        term.home()
        held = first_run_file(new)
        assert term.leave() == 0
    assert list(held) == ["schema", "at", "version"]
    assert held["schema"] == FIRST_RUN_SCHEMA and held["version"] == lab_version()
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?(Z|\+00:00)", str(held["at"]))
    assert time.time() >= before
    assert len(new.model_asked("pull")) == (1 if pulls else 0), "only a y typed at a terminal pulls"


def test_f4_9_the_step_its_lines_its_question_and_then_the_home_prompt(new: Box) -> None:
    with new.terminal(env=TRUE) as term:
        term.wait_for("[y/N]")
        term.submit("y")
        term.home()
        text = term.text()
        term.leave()
    in_order(squeeze(text), [squeeze(one) for one in (SETUP_HEADER, *STEP_LINES, STEP_QUESTION, PULLING, "this folder", NO_MODEL_HOME)])
    assert [line.strip() for line in text.splitlines() if line.strip().startswith("setup")] == list(SETUP_HEADERS)


def test_f4_9_a_step_that_asks_nothing_is_passed_and_the_file_is_written(new: Box) -> None:
    with new.terminal(env={**TRUE, "F4_STEP": "state"}) as term:
        term.home()
        text = term.text()
        assert "[y/N]" not in text
        in_order(squeeze(text), [SETUP_HEADER, squeeze(STEP_STATE), "this folder"])
        first_run_file(new)
        term.leave()


def test_f4_9_first_run_is_skipped_when_the_folder_holds_a_setup_file_and_the_file_is_written(new: Box) -> None:
    new.setup()
    with new.terminal(env=TRUE) as term:
        term.home()
        assert SETUP_HEADER not in term.text() and "[y/N]" not in term.text()
        assert "poisson.toml found, system cs-agents" in term.text()
        term.leave()
    assert new.model_asked("first_run_step") == []
    assert first_run_file(new)["schema"] == FIRST_RUN_SCHEMA


def test_f4_9_while_the_file_is_absent_every_launch_is_a_first_run(new: Box) -> None:
    for _ in range(2):
        with new.terminal(env=TRUE) as term:
            term.wait_for("[y/N]")
            assert fish_left(term.screen.cells()) is not None and SETUP_HEADER in term.text()
            term.kill()
        assert not (new.state / "first-run").exists(), "leaving the step unanswered used up the first run"
    with first_run(new, env=TRUE) as term:
        term.leave()
    with new.terminal(env=TRUE) as term:
        term.home()
        assert term.screen.lines()[0] == BARS and SETUP_HEADER not in term.text()
        assert new.model_asked("first_run_step") == []


def test_f4_9_each_header_carries_its_count_of_the_three_steps(new: Box) -> None:
    """A count `N of M` is printed when there is more than one step, and there are three. While
    the first step's question waits, the later steps are not on the screen yet. It was
    `test_f4_9_the_header_carries_no_count_while_there_is_one_step`."""
    with new.terminal(env=TRUE) as term:
        term.wait_for("[y/N]")
        headers = [line.strip() for line in term.text().splitlines() if line.strip().startswith("setup")]
    assert headers == [SETUP_HEADER]
    plain = new.plain("n")
    assert [line.strip() for line in plain.lines if line.strip().startswith("setup")] == list(SETUP_HEADERS)


@pytest.mark.parametrize("answer,pulls", [("n", False), ("", False), ("y", True)], ids=["n", "an empty line", "y"])
def test_f4_9_in_plain_lines_the_question_is_a_line_and_the_answer_is_read_as_a_line(new: Box, answer: str, pulls: bool) -> None:
    ran = new.plain(answer, "/help")
    assert ran.code == 0, ran.said
    assert STEP_QUESTION + " " in ran.out, "the question is not printed as a line ending in '? [y/N] '"
    in_order(squeeze(ran.out), [SETUP_HEADER, squeeze(STEP_LINES[0]), STEP_QUESTION, "this folder", "the commands and the keys"])
    assert len(new.model_asked("pull")) == (1 if pulls else 0)
    first_run_file(new)
    assert "I have no model" not in ran.out, "the answer to the question was taken as a turn"
