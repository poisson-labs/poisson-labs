"""F4.10 to F4.13: the screen. Which colours the chat may use; text from elsewhere, cleaned
before it is printed; what wrapping never breaks; and the scrollback, which is the terminal's
own."""

from __future__ import annotations

import re

import pytest
from f4_model import STEP_STATE
from f4_support import (
    BARS,
    COBALT,
    FISH_COLOURS,
    HEADLINE,
    HERE_COMMAND,
    LISTED,
    ONE_LINES,
    RAN,
    SENTENCES,
    Box,
    Terminal,
    answered,
    controls,
    cube,
    fish_left,
    in_order,
    not_running,
    refused,
    squeeze,
)

TRUE = {"COLORTERM": "truecolor"}

# --- F4.10 ----------------------------------------------------------------------------------------

RED, YELLOW = (31, 91), (33, 93)


def colours_written(raw: bytes) -> list[tuple[str, tuple[object, ...]]]:
    """Every colour the chat asked the terminal for: `fg` or `bg`, and which."""
    out: list[tuple[str, tuple[object, ...]]] = []
    for found in re.finditer(rb"\x1b\[([0-9;:]*)m", raw):
        codes = [int(code) if code.isdigit() else 0 for code in found.group(1).decode("ascii").replace(":", ";").split(";")]
        at = 0
        while at < len(codes):
            code = codes[at]
            if code in (38, 48):
                ground = "fg" if code == 38 else "bg"
                if codes[at + 1 : at + 2] == [5]:
                    out.append((ground, ("cube", *codes[at + 2 : at + 3])))
                    at += 2
                elif codes[at + 1 : at + 2] == [2]:
                    out.append((ground, ("rgb", *codes[at + 2 : at + 5])))
                    at += 4
                else:
                    out.append((ground, ("unknown", *codes[at:])))
                    at = len(codes)
            elif 30 <= code <= 37 or 90 <= code <= 97:
                out.append(("fg", ("named", code)))
            elif 40 <= code <= 47 or 100 <= code <= 107:
                out.append(("bg", ("named", code)))
            at += 1
    return out


def held_to_the_rule(term: Terminal, colours: str, *, fish: bool = False) -> None:
    """F4.10: the fish's five rows may hold the fish's four colours; everywhere
    else only the bars' cobalt, bold, dim, red on `error:` lines and yellow on `note:` lines.
    No number is coloured."""
    cobalt = ("rgb", *COBALT) if colours == "truecolor" else ("cube", cube(COBALT))
    of_the_fish = {
        ("rgb", *rgb) if colours == "truecolor" else ("cube", cube(rgb)) for rgb in FISH_COLOURS.values() if rgb
    }
    allowed_fg = {cobalt, *(("named", code) for code in RED + YELLOW)} | (of_the_fish if fish else set())
    allowed_bg = of_the_fish if fish else set()
    for ground, colour in colours_written(term.raw):
        assert colour in (allowed_fg if ground == "fg" else allowed_bg), f"the chat asked for the colour {colour} ({ground})"
    rows = term.screen.cells()
    texts = ["".join(cell.ch for cell in row) for row in rows]
    left = fish_left(rows) if fish else None

    def has(y: int, codes: tuple[int, ...]) -> bool:
        return any(cell.look.fg is not None and cell.look.fg[0] == "named" and cell.look.fg[1] in codes for cell in rows[y])

    def under(y: int, codes: tuple[int, ...], word: str) -> bool:
        """Whether a coloured row is a line that starts with this word, or a row such a line
        ran on to."""
        while y >= 0 and has(y, codes):
            if texts[y].lstrip().startswith(word):
                return True
            y -= 1
        return False

    for y, row in enumerate(rows):
        text = texts[y]
        for x, cell in enumerate(row):
            fg, bg = cell.look.fg, cell.look.bg
            if fish and y < 5 and left is not None and left <= x < left + 16:
                assert fg in (None, *of_the_fish) and bg in (None, *of_the_fish), f"a cell of the fish is {fg} on {bg}"
                continue
            assert bg is None, f"row {y}, {text.strip()!r}, has a background colour"
            if fg is None:
                continue
            if fg == cobalt:
                assert cell.ch in BARS and text.strip() == BARS, f"cobalt outside the bars, in {text.strip()!r}"
            elif fg[0] == "named" and fg[1] in RED:
                assert under(y, RED, "error:"), f"red outside an error: line, in {text.strip()!r}"
            elif fg[0] == "named" and fg[1] in YELLOW:
                assert under(y, YELLOW, "note:"), f"yellow outside a note: line, in {text.strip()!r}"
            else:
                raise AssertionError(f"the colour {fg} is on the screen, in {text.strip()!r}")
    answers = [cell for y, row in enumerate(rows) for cell in row if cell.ch.isdigit() and not has(y, RED + YELLOW)]
    assert all(cell.look.fg is None or (fish and cell.look.fg in of_the_fish) for cell in answers), "a number is coloured"


def a_full_session(term: Terminal) -> None:
    for line in ("/help", "/downstream prompts/refunds.md", "/model", "/downstream --pr", "/downstream", "did that make it worse", "/verdict", "/learn", "/doctor"):
        term.submit(line)
    term.type("/")
    term.quiet()
    term.type("do")
    term.quiet()
    term.key("ctrl-c")
    term.quiet()
    term.key("ctrl-c")
    term.quiet()


def scripted(box: Box) -> Box:
    box.setup()
    box.file("prompts/refunds.md")
    box.f7(answered(), refused(), {"raise": "RuntimeError", "text": "F4MARK made up"})
    return box


@pytest.mark.parametrize("colours,env", [("truecolor", TRUE), ("256", {})], ids=["truecolor", "256 colours"])
def test_f4_10_the_only_colours_are_the_cobalt_of_the_bars_and_the_four_meanings(box: Box, colours: str, env: dict[str, str]) -> None:
    scripted(box)
    with box.terminal(env=env) as term:
        term.home()
        a_full_session(term)
        assert "error: an unexpected failure inside poisson" in term.text(), "the session never printed an error: line"
        assert term.leave() == 0
        held_to_the_rule(term, colours)


@pytest.mark.parametrize("colours,env", [("truecolor", TRUE), ("256", {})], ids=["truecolor", "256 colours"])
def test_f4_10_on_a_first_run_the_fish_holds_its_four_colours_and_nothing_else_is_coloured(new: Box, colours: str, env: dict[str, str]) -> None:
    new.tools(prove="0.5.0", trace="0.1.0")
    new.file("prompts/refunds.md")
    new.f7(answered(), refused(), {"raise": "RuntimeError", "text": "F4MARK made up"})
    with new.terminal(env=env) as term:
        term.wait_for("[y/N]")
        term.submit("y")
        term.home()
        a_full_session(term)
        assert term.leave() == 0
        held_to_the_rule(term, colours, fish=True)


def test_f4_10_with_a_model_wording_an_answer_too(box: Box) -> None:
    scripted(box)
    box.f7(answered(), answered())
    box.model(
        route=[{"command": "/downstream", "args": ["prompts/refunds.md"]}],
        word=[{"sentences": ["1 scenario reaches a changed part, and 24 runs were recorded for it."]}, {"sentences": ["F4DROP 99 runs."]}],
    )
    with box.terminal(env=TRUE) as term:
        term.home()
        term.submit("what does the refunds prompt reach")
        term.submit("and again, what does it reach")
        assert "24 runs were recorded" in squeeze(term.text()) and "left out" in term.text()
        assert term.leave() == 0
        held_to_the_rule(term, "truecolor")


def test_f4_10_no_number_in_an_answer_is_coloured_bold_or_not(box: Box) -> None:
    scripted(box)
    with box.terminal(env=TRUE) as term:
        term.home()
        term.submit("/downstream prompts/refunds.md")
        term.leave()
        digits = [cell for row in term.screen.cells()[2:] for cell in row if cell.ch.isdigit()]
        assert len(digits) > 20
        assert all(cell.look.fg is None and cell.look.bg is None for cell in digits)


# --- F4.11 ----------------------------------------------------------------------------------------

ESC = "\x1b"
PLANTS = {
    "a clear-screen sequence": f"refund{ESC}[2J_request",
    "a colour sequence": f"seat{ESC}[31m_change",
    "a window title": f"lost{ESC}]0;F4MARK-title\x07_bag",
    "the alternate screen": f"late{ESC}[?1049h_flight",
    "an escape alone": f"up{ESC}grade",
    "a C1 sequence": "meal\x9b31m_voucher",
    "DEL": "pet\x7f_travel",
    "a bell": "gate\x07_change",
    "a bell and a tab": "group\x07\t_booking",
    "a carriage return": "name\r_change",
    "a line break": "two\n_lines",
}
#: What the chat's cleaning leaves of these two: the whole sequence replaced by U+FFFD.
CLEANED = {"a clear-screen sequence": "refund�_request", "a colour sequence": "seat�_change"}


def planted(what: str) -> dict[str, object]:
    """An answer of F7's with one planted string in every place a string from elsewhere goes:
    a name, a kind, a path, a tool's field (`ran`), and a line's next step."""
    bad = PLANTS[what]
    return answered(
        whole=False,
        lines=[{"sentence": SENTENCES[0], "next": f"poisson mcp install --here {bad}", "about": "repo_not_described"}],
        lists={
            "changed": {"items": [{"node": f"changed-{bad}", "status": f"status-{bad}"}]},
            "reaches": {"items": [{"node": f"reaches-{bad}", "kind": f"kind-{bad}"}]},
            "scenarios": {"items": [{"scenario": f"scenario-{bad}", "outcome": "reached", "reason": "observed", "runs": 24, "reaching": 3}]},
            "not_on_map": {"items": [{"name": f"notonmap-{bad}", "reason": "no_match", "nearest": [f"nearest-{bad}"]}]},
            "unmatched_paths": {"items": [{"path": f"cs-agents:agent/{bad}.py", "repo_described": True}]},
        },
        ran=f"poisson-graph downstream --file agent/{bad}.py --setup poisson.toml",
    )


def clean(text: str, what: str) -> None:
    assert ESC not in text and controls(text) == [], f"{what} reached the output: {controls(text)!r}"
    assert "�" in text, "what was planted was dropped, not replaced by U+FFFD"
    assert "F4MARK-title" in text or what != "a window title" or "lost�" in text


@pytest.mark.parametrize("what", list(PLANTS))
def test_f4_11_a_planted_escape_in_a_name_a_path_or_a_tools_field_never_reaches_the_output(box: Box, what: str) -> None:
    box.setup()
    box.f7(planted(what))
    ran = box.script("/downstream booking-service")
    assert ran.code == 0, ran.said
    clean(ran.said, what)
    for row in ("changed-", "status-", "reaches-", "kind-", "scenario-", "notonmap-", "nearest-", "agent/", "--here "):
        assert row in ran.out, f"the value after {row!r} was dropped whole"
    if what in CLEANED:
        for row in ("changed-", "reaches-", "scenario-", "notonmap-"):
            assert row + CLEANED[what] in ran.out, "the sequence was not replaced whole by one U+FFFD"


@pytest.mark.parametrize("what", [name for name, bad in PLANTS.items() if not set("\n\r\t") & set(bad)])
def test_f4_11_nor_in_what_was_typed(box: Box, what: str) -> None:
    box.setup()
    box.f7(answered(), answered(), answered())
    bad = PLANTS[what]
    ran = box.script(f"/downstream {bad}", f"/downstream --part {bad}", f"/downstream --pr {bad}", f"/{bad}", f"what does {bad} reach")
    assert ran.code == 0, ran.said
    clean(ran.said, what)
    assert "as a part" in ran.out and "this pull request, against" in ran.out


@pytest.mark.parametrize("what", ["a clear-screen sequence", "a window title", "DEL", "a C1 sequence"])
def test_f4_11_nor_in_a_refusals_library_line_or_its_next_step(box: Box, what: str) -> None:
    bad = PLANTS[what]
    box.setup()
    box.f7(refused(library=f"RepoError: {bad}", next=f"poisson mcp install --here {bad}", ran=f"poisson-graph downstream --setup {bad}"))
    ran = box.script("/downstream")
    assert ran.code == 0, ran.said
    clean(ran.said, what)


@pytest.mark.parametrize("what", ["a clear-screen sequence", "a window title", "DEL", "a C1 sequence", "a bell"])
def test_f4_11_nor_in_a_models_sentence_or_the_command_it_chose(box: Box, what: str) -> None:
    """With the guard made to pass everything, so it is the chat that cleans."""
    bad = PLANTS[what]
    box.setup()
    box.f7(answered())
    box.model(route=[{"command": "/downstream", "args": [f"part-{bad}"]}], word=[{"sentences": [f"1 scenario reaches {bad} here."]}])
    ran = box.script("what does it reach", env={"F4_GUARD": "pass"})
    assert ran.code == 0, ran.said
    clean(ran.said, what)
    assert "1 scenario reaches" in ran.out and "worded by" in ran.out, "the sentence was not printed at all"


def test_f4_11_on_a_terminal_a_name_cannot_clear_the_screen_set_the_title_or_switch_screens(box: Box) -> None:
    box.setup()
    box.f7(*(planted(what) for what in ("a clear-screen sequence", "a window title", "the alternate screen", "a C1 sequence")))
    with box.terminal(env=TRUE) as term:
        term.home()
        for _ in range(4):
            term.submit("/downstream booking-service")
        assert term.leave() == 0
        assert term.screen.cleared == [] and term.screen.alt_screen == []
        assert not any("F4MARK" in title for title in term.screen.titles)
        assert all(cell.look.fg is None for row in term.screen.cells()[1:] for cell in row), "a planted colour was drawn"
        text = term.text()
        assert text.count("�") >= 20
        assert "poisson labs" in text, "the top of the session was erased"
        assert text.count("changed-") == 4


# --- F4.12 ----------------------------------------------------------------------------------------

LONG_RAN = (
    "poisson-graph downstream --file prompts/refunds/long-haul-compensation.md "
    "--setup /path/to/cs-agents/poisson.toml --environment local "
    "--as-of 2026-11-20T15:04:09Z --layer .poisson/upstream/layer.json --min-runs 30"
)
LONG_NAME = "irregular_operations_rebooking_with_partner-airline_compensation_and_hotel_voucher_v2"
LONG_PATH = "prompts/refunds/long-haul/europe/compensation-under-regulation-261/after-a-missed-connection.md"
LONG_VALUE = f"{LONG_NAME} · reached · 24 runs"
WIDTHS = (60, 80, 120)


def wide_answer() -> dict[str, object]:
    return answered(
        whole=False,
        lines=[{"sentence": SENTENCES[0], "next": HERE_COMMAND, "about": "repo_not_described"}, {"sentence": SENTENCES[3]}],
        lists={
            "changed": {"items": [{"node": "refunds-prompt", "status": "connected"}]},
            "scenarios": {
                "items": [
                    {"scenario": LONG_NAME, "outcome": "reached", "reason": "observed", "runs": 24, "reaching": 3},
                    {"scenario": "seat_change", "outcome": "not_seen", "reason": "observed", "runs": 31, "reaching": 0},
                ]
            },
        },
        ran=LONG_RAN,
    )


def whole_value(logical: list[str], label: str, value: str) -> str:
    """The one line a value is on, whole, after its label or alone on the row below it."""
    held = [line for line in logical if value in line]
    assert len(held) == 1, f"the value of {label} is not whole on one line; it was broken, cut or printed twice:\n" + "\n".join(logical)
    line = held[0]
    assert re.fullmatch(rf"\s*({re.escape(label)}\s+)?{re.escape(value)}", line), f"something was added to the value: {line!r}"
    return line


@pytest.mark.parametrize("cols", WIDTHS)
def test_f4_12_a_command_a_path_or_a_name_is_never_broken_by_wrapping(box: Box, cols: int) -> None:
    box.setup()
    box.f7(wide_answer())
    with box.terminal(env=TRUE, cols=cols, rows=40) as term:
        term.home()
        term.submit(f"/downstream --file {LONG_PATH}")
        logical = term.screen.logical()
        term.leave()
    ran = whole_value(logical, "ran", LONG_RAN)
    whole_value(logical, "scenarios", LONG_VALUE)
    whole_value(logical, "next", HERE_COMMAND)
    assert len([line for line in logical if f"{LONG_PATH}, as a file" in line]) == 1, "the path asked about was broken"
    column = len(ran) - len(ran.lstrip())
    if not ran.lstrip().startswith("ran"):
        above = logical[logical.index(ran) - 1]
        assert above.strip() == "ran", "a value that does not fit does not start on the row below its label"
        step = next(line for line in logical if HERE_COMMAND in line)
        assert column == step.index(HERE_COMMAND), "it does not start at the value column"


@pytest.mark.parametrize("cols", WIDTHS)
def test_f4_12_a_ran_value_copied_from_the_output_is_f7s_byte_for_byte(box: Box, cols: int) -> None:
    box.setup()
    box.file("prompts/refunds.md")
    box.f7(wide_answer(), answered())
    with box.terminal(env=TRUE, cols=cols, rows=40) as term:
        term.home()
        term.submit("/downstream prompts/refunds.md")
        term.submit("/downstream prompts/refunds.md")
        logical = term.screen.logical()
        term.leave()
    for ran in (LONG_RAN, RAN):
        copied = whole_value(logical, "ran", ran).strip()
        copied = copied[3:].strip() if copied.startswith("ran ") else copied
        assert copied.encode("utf-8") == ran.encode("utf-8")


@pytest.mark.parametrize("how", ["a script", "plain lines", "a terminal with NO_COLOR at 60 columns"])
def test_f4_12_in_plain_lines_too(box: Box, how: str) -> None:
    box.setup()
    box.f7(wide_answer())
    line = f"/downstream --file {LONG_PATH}"
    if how == "a script":
        lines = box.script(line).lines
    elif how == "plain lines":
        lines = box.plain(line).lines
    else:
        with box.terminal(env={"NO_COLOR": "1"}, cols=60, rows=40) as term:
            term.quiet()
            term.submit(line)
            lines = term.screen.logical()
            term.leave()
    whole_value(lines, "ran", LONG_RAN)
    whole_value(lines, "scenarios", LONG_VALUE)
    assert len([one for one in lines if f"{LONG_PATH}, as a file" in one]) == 1


@pytest.mark.parametrize("cols", WIDTHS)
def test_f4_12_prose_wraps_at_the_windows_width_with_a_hanging_indent(box: Box, cols: int) -> None:
    box.setup()
    box.file("prompts/refunds.md")
    box.f7(answered())
    with box.terminal(env=TRUE, cols=cols, rows=40) as term:
        term.home()
        term.submit("/downstream prompts/refunds.md")
        rows = term.screen.all_rows()
        texts = term.screen.lines()
        term.leave()
    start = next(at for at, text in enumerate(texts) if HEADLINE[:30] in text)
    column = texts[start].index(HEADLINE[:30])
    taken = [texts[start]]
    while squeeze(HEADLINE) not in squeeze(" ".join(taken)):
        taken.append(texts[start + len(taken)])
    assert not any(ran_on for _, ran_on in rows[start : start + len(taken)]), "the sentence ran past the edge: it was not wrapped"
    assert all(len(text) <= cols for text in taken)
    for text in taken[1:]:
        assert len(text) - len(text.lstrip()) == column, "the rows under the first do not hang under its column"
    assert (len(taken) > 1) == (column + len(HEADLINE) > cols)


def test_f4_12_an_address_is_never_broken_by_wrapping(new: Box) -> None:
    with new.terminal(env={**TRUE, "F4_STEP": "state"}, cols=60) as term:
        term.home()
        assert squeeze(STEP_STATE) in squeeze(term.text())
        assert any("https://ollama.com/download" in row for row in term.screen.lines()), "the address was broken:\n" + term.text()
        term.leave()


# --- F4.13 ----------------------------------------------------------------------------------------

ALT = (b"\x1b[?1049h", b"\x1b[?47h", b"\x1b[?1047h", b"\x1b[?1049l", b"\x1b[?47l", b"\x1b[?1047l")


def test_f4_13_after_exit_every_answer_is_still_in_the_scrollback(box: Box) -> None:
    box.setup()
    box.file("prompts/refunds.md")
    box.f7(answered())
    with box.terminal(env=TRUE, rows=12) as term:
        term.home()
        for line in ("/help", "/downstream prompts/refunds.md", "/doctor", "/learn", "did that make it worse", "/verdict"):
            term.submit(line)
        assert term.leave() == 0
        assert len(term.screen.scrollback) > 30, "the session did not scroll the window"
        in_order(
            squeeze(term.text()),
            [
                "poisson labs",
                *[squeeze(f"{command} {ONE_LINES[command]}") for command in LISTED],
                "downstream prompts/refunds.md, as a file",
                HEADLINE,
                *SENTENCES,
                RAN,
                "coding agents",
                "words no model",
                "I have no model to read that with. Closest command: /help.",
                squeeze(not_running("/verdict")),
            ],
        )
        assert term.screen.cleared == [], "the window or the scrollback was erased"
        assert term.screen.alt_screen == []


@pytest.mark.parametrize("first", [True, False], ids=["a first run", "a later launch"])
def test_f4_13_the_chat_never_writes_the_alternate_screen_sequences(new: Box, first: bool) -> None:
    new.file("prompts/refunds.md")
    new.f7(answered())
    new.model(route=[{"command": "/downstream", "args": ["prompts/refunds.md"]}], word=[{"sentences": ["1 scenario is reached."]}])
    if not first:
        new.seen()
    with new.terminal(env=TRUE) as term:
        if first:
            term.wait_for("[y/N]")
            term.submit("n")
        term.home()
        term.submit("/help")
        term.submit("what does the refunds prompt reach")
        term.type("/do")
        term.quiet()
        term.key("tab")
        term.quiet()
        term.key("ctrl-c")
        term.quiet()
        term.key("up")
        term.quiet()
        term.key("ctrl-c")
        term.quiet()
        term.key("ctrl-c")
        term.quiet()
        term.key("ctrl-c")
        assert term.left() == 130
        for sequence in ALT:
            assert sequence not in term.raw, "the chat switched to the alternate screen"
        assert term.screen.alt_screen == [] and term.screen.cleared == []
