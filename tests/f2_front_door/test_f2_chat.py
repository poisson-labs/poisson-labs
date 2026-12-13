"""F2's tests for `poisson` typed alone, which opens the terminal chat. Each test here takes the
place of an older one, which `f2_chat.py` lists and takes out of the run.

These tests run the lab as built, through F2's own box: standard input is never a terminal
there, so `poisson` alone is the chat's script mode with nothing to read. What only a real
terminal can show is held in `tests/f4_chat/`.
"""

from __future__ import annotations

import importlib

import pytest
from f2_support import (
    ALONE_COMMANDS,
    BARS,
    FORMS,
    HELPS,
    READY,
    RESERVED_COMMANDS,
    RESERVED_FLAGS,
    RESERVED_TABLE,
    SCENES,
    Box,
    alone,
    lab_version,
    plain,
    reserved_in_spec,
    unbuilt,
)

pytest_plugins = ("f2_chat",)

#: The chat's line in `poisson --help`.
CHAT_LINE = "  poisson                                  open the chat"
#: Where a real model access module looks for Ollama: a port of this machine nothing answers on.
QUIET = {"OLLAMA_HOST": "http://127.0.0.1:9"}
STATE = "home/.local/state"


def stage_2() -> None:
    """Every test here starts by importing the chat, in its own call, so that without it each
    is a plain failure with one reason: the module is missing."""
    importlib.import_module("poisson_labs.chat")


def unbuilt_at_stage_2(text: str) -> list[str]:
    """F2.4 with the chat built: the word "chat" may be printed; a reserved command, a
    reserved flag, "login", "dashboard" and "Poisson Cloud" still may not."""
    return [name for name in unbuilt(text) if name != "chat"]


def typed_alone(box: Box, **how: object):  # type: ignore[no-untyped-def]
    env = {**QUIET, **(how.pop("env", None) or {})}  # type: ignore[dict-item]
    return box.run(env=env, **how)  # type: ignore[arg-type]


# --- the list itself ------------------------------------------------------------------------------


def test_f2_stage_2_every_listed_test_is_still_in_the_frozen_files() -> None:
    """A listed test that has gone from the older files, or been renamed, is a list to mend."""
    stage_2()
    from f2_chat import FOUND, LOOKED, SUPERSEDED  # here, so pytest loads it as a plugin first

    files = {name.split("::")[0] for name in SUPERSEDED}
    if not files <= LOOKED:
        pytest.skip("the frozen files were not part of this run")
    assert set(SUPERSEDED) - FOUND == set()
    assert len(SUPERSEDED) == 22


def test_f2_stage_2_makes_one_row_of_the_reserved_table_live() -> None:
    """The reserved table's first row, `poisson` alone, is the only row marked 2: the one that
    works now. The reserved commands and flags are untouched by it."""
    stage_2()
    rows = [row for row in RESERVED_TABLE.read_text(encoding="utf-8").splitlines() if row.startswith("| `")]
    live = [row for row in rows if row.split("|")[3].strip() == "2"]
    assert len(live) == 1 and live[0].split("|")[1].strip() == "`poisson` alone"
    assert "opens the terminal chat" in live[0]
    commands, flags = reserved_in_spec()
    assert commands == set(RESERVED_COMMANDS) and flags == RESERVED_FLAGS


# --- F2.2 -----------------------------------------------------------------------------------------


def test_f2_2_typed_alone_into_a_pipe_it_prints_the_name_line_and_no_command_list(box: Box) -> None:
    stage_2()
    ran = typed_alone(box)
    assert ran.code == 0, ran.said
    assert ran.lines[0] == f"poisson labs  {lab_version()}"
    assert ran.out.endswith("\n") and ran.err == ""
    assert ran.out.splitlines() != alone(), "typed alone it still prints the old screen"
    for line in ALONE_COMMANDS:
        assert line not in ran.lines, "the command list is still printed by poisson alone; it is --help's now"


def test_f2_2_into_a_pipe_there_are_no_bars_and_no_colour_at_stage_2(box: Box) -> None:
    stage_2()
    for env in ({}, {"NO_COLOR": "1"}, {"TERM": "xterm-256color", "COLORTERM": "truecolor"}):
        ran = typed_alone(box, env=env)
        assert ran.code == 0, ran.said
        assert not set(BARS) & set(ran.out) and not set("▀▄") & set(ran.out)
        assert "\x1b" not in ran.out
        assert ran.lines[0] == f"poisson labs  {lab_version()}"


def test_f2_2_with_input_not_a_terminal_there_are_no_bars_even_on_a_terminal(box: Box) -> None:
    """With standard input not a terminal the chat is in script mode, which writes plain
    lines whatever standard output is."""
    stage_2()
    ran = typed_alone(box, terminal=True, env={"COLORTERM": "truecolor"})
    assert ran.code == 0, ran.said
    assert not set(BARS) & set(ran.out) and "\x1b" not in ran.out
    assert ran.lines[0] == f"poisson labs  {lab_version()}"


def test_f2_2_on_a_terminal_with_no_color_set_there_are_no_bars_at_stage_2(box: Box) -> None:
    stage_2()
    ran = typed_alone(box, terminal=True, env={"NO_COLOR": "1"})
    assert ran.code == 0, ran.said
    assert not set(BARS) & set(ran.out)
    assert "\x1b" not in ran.out
    assert ran.lines[0] == f"poisson labs  {lab_version()}"


def test_f2_2_typed_alone_it_writes_only_its_own_state_folder_and_starts_nothing(box: Box) -> None:
    stage_2()
    box.setup()
    before = box.picture()
    ran = typed_alone(box)
    assert ran.code == 0, ran.said
    after = box.picture()
    changed = {key for key in set(before) | set(after) if before.get(key) != after.get(key)}
    outside = sorted(key for key in changed if key not in ("home/.local", STATE) and not key.startswith(STATE + "/poisson-labs"))
    assert outside == [], f"typed alone it wrote outside its state folder: {outside}"
    assert box.programs() == [] and box.git_runs() == []


# --- F2.4 -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("flag", ["--help", "-h"])
def test_f2_4_the_help_of_poisson_names_the_chat_and_nothing_unbuilt(box: Box, flag: str) -> None:
    """The chat's line is the one place the word "open" stands in help: it opens the chat, and is
    not the reserved command `poisson open FILE`."""
    stage_2()
    ran = box.run(flag)
    assert ran.code == 0, ran.said
    assert ran.lines.count(CHAT_LINE) == 1, "help does not hold the chat's line"
    for line in ALONE_COMMANDS:
        assert ran.lines.count(line) == 1, f"help does not hold the command list's line {line!r}"
    rest = "\n".join(line for line in ran.said.splitlines() if line != CHAT_LINE)
    assert unbuilt_at_stage_2(rest) == []


def test_f2_4_the_other_help_texts_are_as_they_were(box: Box) -> None:
    stage_2()
    for line in HELPS:
        if line[0] in ("--help", "-h"):
            continue
        if line[0] == "mcp":
            box.as_built()
        ran = box.run(*line)
        assert ran.code == 0 and unbuilt(ran.said) == [], line


@pytest.mark.parametrize("terminal", [False, True], ids=["into a pipe", "on a terminal"])
def test_f2_4_typed_alone_it_names_nothing_unbuilt_at_stage_2(box: Box, terminal: bool) -> None:
    stage_2()
    for scene in ("an empty folder", "installed"):
        SCENES[scene][0](box)
        ran = typed_alone(box, terminal=terminal)
        assert ran.code == 0, ran.said
        assert unbuilt_at_stage_2(plain(ran.said)) == []


# --- F2.5, F2.18, F2.19: `--dir` typed alone ------------------------------------------------------


@pytest.mark.parametrize("line", [("--dir", "."), ("--dir=.",)], ids=" ".join)
def test_f2_5_dir_is_taken_typed_alone_at_stage_2(box: Box, line: tuple[str, ...]) -> None:
    """`poisson --dir FOLDER` opens the chat acting in FOLDER. `version` still takes no
    `--dir`: the older test in `test_f2_tree.py` holds that."""
    stage_2()
    box.setup()
    ran = box.run(*line, env=QUIET)
    assert ran.code == 0, ran.said
    assert ran.lines[0] == f"poisson labs  {lab_version()}" and ran.err == ""
    there = box.run("--dir", str(box.project), cwd=box.outside, env=QUIET)
    assert (there.code, there.out, there.err) == (ran.code, ran.out, ran.err), "--dir does not mean act as if run in that folder"


def test_f2_18_dir_with_no_value_is_an_error_on_standard_error(box: Box) -> None:
    stage_2()
    ran = box.run("--dir")
    assert ran.out == ""
    assert ran.err.strip() != "" and ran.err.endswith("\n")


def test_f2_19_dir_with_no_value_typed_alone_is_exit_2(box: Box) -> None:
    stage_2()
    box.setup()
    before = box.picture()
    for line in (("--dir",), ("--dir", str(box.project / "no-such-folder")), ("--dir", ".", "--bogus")):
        ran = box.run(*line)
        assert ran.code == 2, ran.said
        assert ran.out == "" and len(ran.err.splitlines()) == 1 and "Traceback" not in ran.err
    assert box.picture() == before


# --- F2.8, F2.20 ----------------------------------------------------------------------------------


def test_f2_8_on_a_terminal_too_at_stage_2(box: Box) -> None:
    stage_2()
    script = typed_alone(box, form="script", terminal=True)
    module = typed_alone(box, form="module", terminal=True)
    assert script.code == 0, script.said
    assert (module.code, module.out, module.err) == (script.code, script.out, script.err)
    assert script.lines[0] == f"poisson labs  {lab_version()}"


def test_f2_20_typed_alone_it_starts_no_program_and_needs_no_network(box: Box) -> None:
    """F4.4 lets the chat try this machine's own Ollama and nothing else. With every socket made
    to raise it opens all the same, and starts no program."""
    stage_2()
    SCENES["installed"][0](box)
    barred = typed_alone(box, env={"F2_NO_NETWORK": "1"})
    assert barred.code == 0, barred.said
    assert barred.lines[0] == f"poisson labs  {lab_version()}" and "Traceback" not in barred.err
    assert box.audit("program") == [] and box.git_runs() == []
    free = typed_alone(box)
    assert free.code == 0 and box.audit("program") == [] and box.git_runs() == []


# --- `poisson help`, and a terminal that is not UTF-8 ---------------------------------------------


@pytest.mark.parametrize("form", FORMS)
def test_f2b_2_poisson_help_prints_what_poisson_help_flag_prints(box: Box, form: str) -> None:
    """`poisson help` prints what `poisson --help` prints, and never opens the chat."""
    stage_2()
    box.setup()
    before = box.picture()
    flag = box.run("--help", form=form)
    ran = box.run("help", form=form)
    assert (ran.code, ran.out, ran.err) == (flag.code, flag.out, flag.err)
    assert ran.code == 0 and ran.lines.count(CHAT_LINE) == 1
    assert box.picture() == before, "poisson help opened the chat"


def test_f2b_2_on_a_terminal_too_at_stage_2(box: Box) -> None:
    stage_2()
    ran = box.run("help", terminal=True)
    assert ran.code == 0, ran.said
    assert ran.out == box.run("--help", terminal=True).out
    assert CHAT_LINE in ran.out.splitlines() and not set(BARS) & set(ran.out)


def test_f2b_8_into_a_terminal_that_is_not_utf_8_doctor_and_poisson_alone_still_answer(box: Box) -> None:
    stage_2()
    SCENES["installed"][0](box)
    ascii_only = {"PYTHONUTF8": "0", "PYTHONIOENCODING": "ascii", "LC_ALL": "C"}
    ran = box.doctor(env=ascii_only)
    assert ran.code == 0, ran.said
    assert ran.lines[-1] == READY and "found ? system cs-agents" in ran.out
    alone_ran = typed_alone(box, env=ascii_only)
    assert alone_ran.code == 0, alone_ran.said
    assert alone_ran.lines[0] == f"poisson labs  {lab_version()}" and "Traceback" not in alone_ran.err
