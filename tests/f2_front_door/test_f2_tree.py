"""F2.1 to F2.8: the command tree, `poisson` typed alone, words outside the tree, the reserved
names, prefixes, help, and `python -m poisson_labs`."""

from __future__ import annotations

import re

import pytest
from f2_support import (
    AFTER_A_WORD,
    ALIKE,
    ALONE_COMMANDS,
    BARS,
    COMMANDS,
    EVERY_LINE,
    F2_3_NAMES,
    F6S,
    FIRST_WORDS,
    FOR_WORDS,
    HELP_FLAGS,
    HELPS,
    MADE_UP,
    MCP,
    NO_SUCH,
    NOT_SHOWN,
    OWN,
    PREFIX_F6,
    PREFIX_OWN,
    RESERVED_COMMANDS,
    RESERVED_FLAG_LINES,
    RESERVED_FLAG_LINES_F6,
    RESERVED_FLAGS,
    TREE,
    UPSTREAM,
    Box,
    Command,
    alone,
    lab_version,
    line_id,
    no_command,
    one_document,
    plain,
    reserved_in_spec,
    unbuilt,
)

_FLAG = re.compile(r"(?<![A-Za-z0-9_-])(--[a-z][a-z-]*|-[a-z])(?![A-Za-z0-9_-])")


def run(box: Box, line: tuple[str, ...], **how: object):
    """Run one argument list: with made-up packages, or as built when the command is F6's."""
    if line[:1] == ("mcp",):
        box.as_built()
    return box.run(*line, **how)


def under(command: Command) -> set[str]:
    """The flags of a command and of every command under it."""
    return set().union(*(flags for at, flags in TREE.items() if at[: len(command)] == command))


def wrong(ran: object) -> None:
    """The command line is wrong. Exit 2, nothing on standard output, a line on standard
    error, and no traceback."""
    assert ran.code == 2, ran.said  # type: ignore[attr-defined]
    assert ran.out == ""  # type: ignore[attr-defined]
    assert ran.err.strip() != ""  # type: ignore[attr-defined]
    assert "Traceback" not in ran.err  # type: ignore[attr-defined]


# --- F2.1 -----------------------------------------------------------------------------------------


def test_f2_1_the_tree_is_version_doctor_mcp_and_mcp_install_with_section_3s_flags() -> None:
    assert COMMANDS == (("version",), ("doctor",), ("up",), ("down",), ("init",), ("setup",), ("approve",), ("github", "setup"), ("github", "run"),
                        ("open",), ("demo",), ("look",), ("pin", "verify"), ("mcp",), ("mcp", "install"))
    assert TREE == {
        (): {"--help", "-h", "--version"},
        ("version",): {"--json"},
        ("doctor",): {"--json", "--dir"},
        ("up",): {"--port", "--foreground"},
        ("down",): set(),
        ("init",): {"--dir"},
        ("setup",): {"--dir"},
        ("approve",): {"--cap"},
        ("github", "setup"): set(),
        ("github", "run"): set(),
        ("open",): set(),
        ("demo",): {"--work", "--no-open"},
        ("look",): {"--demo", "--work", "--no-open"},
        ("pin", "verify"): {"--path"},
        ("mcp",): {"--dir", "--setup"},
        ("mcp", "install"): {"--for", "--here", "--repo", "--accept", "--repair", "--skill", "--dir"},
    }
    assert tuple(sorted({command[0] for command in COMMANDS})) == FIRST_WORDS
    assert [command for command in COMMANDS if len(command) > 1] == [("github", "setup"), ("github", "run"), ("pin", "verify"), ("mcp", "install")]


@pytest.mark.parametrize("command", list(TREE), ids=[line_id(c) for c in TREE])
def test_f2_1_a_commands_help_names_its_flags_and_no_flag_outside_the_tree(box: Box, command: Command) -> None:
    ran = run(box, (*command, "--help"))
    assert ran.code == 0, ran.said
    named = set(_FLAG.findall(ran.out))
    assert TREE[command] - HELP_FLAGS <= named, "a flag of this command is not in its help"
    assert named <= under(command) | HELP_FLAGS, "the help names a flag this command does not have"


def test_f2_1_the_help_of_poisson_names_the_three_first_words(box: Box) -> None:
    ran = box.run("--help")
    assert ran.code == 0, ran.said
    for word in FIRST_WORDS:
        assert re.search(rf"(?<![\w-]){word}(?![\w-])", ran.out), f"{word} is not in the help"


def test_f2_1_the_help_of_mcp_names_install_and_the_help_of_install_names_the_four_clients(box: Box) -> None:
    box.as_built()
    assert re.search(r"(?<![\w-])install(?![\w-])", box.run("mcp", "--help").out)
    install = box.run("mcp", "install", "--help").out
    for word in FOR_WORDS:
        assert re.search(rf"(?<![\w-]){word}(?![\w-])", install), f"{word} is not in the help"


@pytest.mark.parametrize(
    "line",
    [("--version",), ("version", "--json"), ("doctor", "--json"), ("doctor", "--dir", "."), ("doctor", "--json", "--dir", ".")],
    ids=line_id,
)
def test_f2_1_each_flag_of_version_and_doctor_is_taken(box: Box, line: tuple[str, ...]) -> None:
    # The flags of `mcp` and `mcp install` are taken in F6.4, F6.5, F6.21, F6.25 and F6.30.
    ran = box.run(*line)
    assert ran.code == 0, ran.said


@pytest.mark.parametrize(
    "line",
    [("version", "install"), ("doctor", "install"), ("doctor", "version"), ("version", "doctor"), ("mcp", "version"), ("mcp", "doctor"), ("mcp", "install", "install")],
    ids=line_id,
)
def test_f2_1_no_command_has_another_under_it_but_mcp_install(box: Box, line: tuple[str, ...]) -> None:
    wrong(run(box, line))


# --- F2.2 -----------------------------------------------------------------------------------------


def test_f2_2_typed_alone_into_a_pipe_it_prints_the_name_line_and_the_four_commands(box: Box) -> None:
    ran = box.run()
    assert ran.code == 0, ran.said
    assert ran.out.splitlines() == alone()
    assert ran.out.endswith("\n") and ran.err == ""
    assert ran.lines[0] == f"poisson labs  {lab_version()}"
    assert ran.lines[2:] == list(ALONE_COMMANDS)


def test_f2_2_into_a_pipe_there_are_no_bars_and_no_colour(box: Box) -> None:
    for env in ({}, {"NO_COLOR": "1"}, {"TERM": "xterm-256color", "COLORTERM": "truecolor"}):
        ran = box.run(env=env)
        assert ran.code == 0, ran.said
        assert BARS not in ran.out and not set(BARS) & set(ran.out)
        assert "\x1b" not in ran.out
        assert ran.out.splitlines() == alone()


def test_f2_2_on_a_terminal_the_bars_come_first_in_colour(box: Box) -> None:
    ran = box.run(terminal=True)
    assert ran.code == 0, ran.said
    lines = ran.out.splitlines()
    assert plain(lines[0]) == BARS
    assert "\x1b[" in lines[0], "the bars are not coloured on a terminal that takes colour"
    assert [plain(line) for line in lines[1:]] == alone()
    assert ran.err == ""


def test_f2_2_on_a_terminal_with_no_color_set_there_are_no_bars(box: Box) -> None:
    ran = box.run(terminal=True, env={"NO_COLOR": "1"})
    assert ran.code == 0, ran.said
    assert not set(BARS) & set(ran.out)
    assert "\x1b" not in ran.out
    assert ran.out.splitlines() == alone()


def test_f2_2_typed_alone_it_changes_nothing_and_starts_nothing(box: Box) -> None:
    box.setup()
    before = box.picture()
    ran = box.run()
    assert ran.code == 0, ran.said
    assert box.picture() == before
    assert box.programs() == [] and box.git_runs() == []


# --- F2.3 -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("word", [*RESERVED_COMMANDS, *MADE_UP])
def test_f2_3_a_word_outside_the_tree_gets_the_one_line_and_exit_2(box: Box, word: str) -> None:
    ran = box.run(word)
    assert ran.code == 2, ran.said
    assert ran.out == ""
    assert ran.err == no_command(word) + "\n"


def test_f2_3_a_reserved_name_and_a_made_up_word_get_the_same_line(box: Box) -> None:
    made_up = box.run("frobnicate")
    assert made_up.err == no_command("frobnicate") + "\n"
    for word in F2_3_NAMES:
        ran = box.run(word)
        assert (ran.code, ran.out) == (made_up.code, made_up.out) == (2, "")
        assert ran.err.replace(f'"{word}"', '"frobnicate"') == made_up.err


def test_f2_3_the_table_of_reserved_names_is_the_specs() -> None:
    commands, flags = reserved_in_spec()
    assert commands == set(RESERVED_COMMANDS), "f2_support and f2_reserved.md differ on commands"
    assert flags == RESERVED_FLAGS, "f2_support and f2_reserved.md differ on flags"
    assert set(F2_3_NAMES) == set(RESERVED_COMMANDS), "F2.3's list and f2_reserved.md differ"
    assert len(set(RESERVED_COMMANDS)) == len(RESERVED_COMMANDS) == 2


@pytest.mark.parametrize("line", AFTER_A_WORD, ids=line_id)
def test_f2_3_what_follows_the_word_changes_nothing(box: Box, line: tuple[str, ...]) -> None:
    ran = box.run(*line)
    assert ran.code == 2, ran.said
    assert ran.out == ""
    assert ran.err == no_command(line[0]) + "\n"


@pytest.mark.parametrize("word", RESERVED_COMMANDS)
def test_f2_3_a_reserved_name_does_nothing(box: Box, word: str) -> None:
    box.setup()
    before = box.picture()
    box.run(word, env={"F2_NO_NETWORK": "1"})
    assert box.picture() == before
    assert box.programs() == [] and box.audit("network") == [] and box.audit("write") == []


# --- F2.4 -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("line", HELPS, ids=line_id)
def test_f2_4_no_help_text_names_anything_unbuilt(box: Box, line: tuple[str, ...]) -> None:
    ran = run(box, line)
    assert ran.code == 0, ran.said
    assert unbuilt(ran.said) == []


@pytest.mark.parametrize("terminal", [False, True], ids=["into a pipe", "on a terminal"])
def test_f2_4_typed_alone_it_names_nothing_unbuilt(box: Box, terminal: bool) -> None:
    ran = box.run(terminal=terminal)
    assert ran.code == 0, ran.said
    assert unbuilt(plain(ran.said)) == []


@pytest.mark.parametrize("line", [("version",), ("--version",), ("version", "--json")], ids=line_id)
def test_f2_4_version_names_nothing_unbuilt(box: Box, line: tuple[str, ...]) -> None:
    for world in ({}, {"upstream": None, "mcp": None}):
        box.world(**world)
        ran = box.run(*line)
        assert ran.code == 0, ran.said
        assert unbuilt(ran.said) == []


DOCTOR_SCENES = ("an empty folder", "before any install", "installed", "nothing installed", "an old sdk", "no git")


@pytest.mark.parametrize("json_flag", [(), ("--json",)], ids=["the screen", "--json"])
@pytest.mark.parametrize("scene", DOCTOR_SCENES)
def test_f2_4_doctor_names_nothing_unbuilt(box: Box, scene: str, json_flag: tuple[str, ...]) -> None:
    if scene != "an empty folder":
        box.setup()
    if scene == "installed":
        box.register(repos={"booking-service": box.repo("booking-service"), "pricing-service": box.repo("pricing-service", exists=False)})
        box.runs()
        for client in ("claude-code", "cursor", "codex"):
            box.client(client)
    if scene == "nothing installed":
        box.world(upstream=None, mcp=None)
    if scene == "an old sdk":
        box.world(mcp="1.27.0", downstream=False)
    if scene == "no git":
        box.git(None)
    ran = box.doctor(*json_flag)
    assert ran.code in (0, 1), ran.said
    assert ran.out.strip() != ""
    assert unbuilt(ran.said) == []


@pytest.mark.parametrize("why", list(NOT_SHOWN))
def test_f2_4_a_word_that_is_not_1_to_32_lowercase_letters_digits_or_hyphens_is_not_shown(box: Box, why: str) -> None:
    word = NOT_SHOWN[why]
    ran = box.run(word)
    assert ran.code == 2, ran.said
    assert ran.out == ""
    assert ran.err == NO_SUCH + "\n"


@pytest.mark.parametrize("word", ["a", "a" * 32, "0", "9-9", "x" * 31 + "-"])
def test_f2_4_a_word_of_1_to_32_lowercase_letters_digits_or_hyphens_is_shown(box: Box, word: str) -> None:
    ran = box.run(word)
    assert (ran.code, ran.out) == (2, "")
    assert ran.err == no_command(word) + "\n"


def test_f2_4_the_line_for_an_unknown_word_holds_the_word_the_commands_and_nothing_else(box: Box) -> None:
    assert unbuilt(NO_SUCH) == [] and unbuilt(no_command("frobnicate")) == []
    for word in RESERVED_COMMANDS:
        ran = box.run(word)
        assert ran.err == no_command(word) + "\n", "the line says more than the word and the commands"
        assert unbuilt(ran.err.replace(f'"{word}"', '""')) == []
        assert ran.out == ""


# --- F2.5 -----------------------------------------------------------------------------------------


def test_f2_5_no_command_or_flag_of_stage_1_is_a_reserved_name() -> None:
    # Like for like: a reserved command against the commands, a reserved flag
    # against the flags. `--setup FILE` is F6's flag and is not the command `poisson setup`.
    words = {word for command in COMMANDS for word in command}
    assert not words & set(RESERVED_COMMANDS)
    flags = set().union(*TREE.values())
    assert not flags & set(RESERVED_FLAGS)


@pytest.mark.parametrize("why", [*RESERVED_FLAG_LINES, *RESERVED_FLAG_LINES_F6])
def test_f2_5_a_reserved_flag_is_taken_by_no_command(box: Box, why: str) -> None:
    line = {**RESERVED_FLAG_LINES, **RESERVED_FLAG_LINES_F6}[why]
    box.setup()
    before = box.picture()
    wrong(run(box, line))
    assert box.picture() == before, "a command with a reserved flag wrote something"


@pytest.mark.parametrize("command", [("version",), ("doctor",)], ids=line_id)
def test_f2_5_json_means_one_json_document_and_nothing_else_on_standard_output(box: Box, command: Command) -> None:
    ran = box.run(*command, "--json")
    assert ran.code == 0, ran.said
    doc, keys = one_document(ran.out)
    assert keys[0] == "schema" and doc["schema"].startswith("poisson.cli.")
    assert ran.err == ""


@pytest.mark.parametrize("line", [("--json",), ("mcp", "--json"), ("mcp", "install", "--for", "generic", "--json")], ids=line_id)
def test_f2_5_json_is_taken_only_by_version_and_doctor(box: Box, line: tuple[str, ...]) -> None:
    wrong(run(box, line))


def test_f2_5_dir_means_act_as_if_run_in_that_folder(box: Box) -> None:
    # For `mcp` and `mcp install`, F6.4 and F6.21 hold the same meaning.
    box.setup()
    box.register(repos={"booking-service": box.repo("booking-service")})
    box.client("claude-code")
    there = box.doctor()
    assert there.code == 0, there.said
    elsewhere = box.outside / "elsewhere"
    elsewhere.mkdir()
    before = box.picture()
    for given, cwd in ((str(box.project), elsewhere), ("cs-agents", box.project.parent), (".", box.project)):
        ran = box.doctor("--dir", given, cwd=cwd)
        assert (ran.code, ran.out, ran.err) == (there.code, there.out, there.err)
        assert box.facts("--dir", given, cwd=cwd) == box.facts()
    assert box.picture() == before


def test_f2_5_without_dir_doctor_acts_in_the_folder_it_is_run_in(box: Box) -> None:
    box.setup()
    elsewhere = box.outside / "elsewhere"
    elsewhere.mkdir()
    assert box.facts()["poisson_toml"] == "found"
    assert box.facts(cwd=elsewhere)["poisson_toml"] == "not_found"


@pytest.mark.parametrize("what", ["a folder that is not there", "a file"])
def test_f2_5_a_dir_that_is_not_a_folder_is_exit_2_with_one_line(box: Box, what: str) -> None:
    # As F6.4 has it for the server.
    target = box.project / "not-there"
    if what == "a file":
        target.write_text("", encoding="utf-8")
    for json_flag in ((), ("--json",)):
        ran = box.doctor(*json_flag, "--dir", str(target))
        assert ran.code == 2, ran.said
        assert ran.out == ""
        assert len(ran.err.splitlines()) == 1 and ran.err.strip()


@pytest.mark.parametrize("line", [("--dir", "."), ("version", "--dir", ".")], ids=line_id)
def test_f2_5_dir_is_not_taken_typed_alone_or_by_version(box: Box, line: tuple[str, ...]) -> None:
    wrong(box.run(*line))


# --- F2.6 -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("line", [*PREFIX_OWN, *PREFIX_F6], ids=line_id)
def test_f2_6_a_shortened_command_or_flag_is_exit_2(box: Box, line: tuple[str, ...]) -> None:
    box.setup()
    before = box.picture()
    wrong(run(box, line))
    assert box.picture() == before


@pytest.mark.parametrize("line", ALIKE, ids=line_id)
def test_f2_6_a_word_like_a_command_is_exit_2(box: Box, line: tuple[str, ...]) -> None:
    wrong(run(box, line))


@pytest.mark.parametrize("word", ["doc", "ver", "d", "v", "m", "mc", "docto", "versio"])
def test_f2_6_a_shortened_first_word_gets_the_line_for_a_word_outside_the_tree(box: Box, word: str) -> None:
    ran = box.run(word)
    assert (ran.code, ran.out) == (2, "")
    assert ran.err == no_command(word) + "\n"
    assert box.git_runs() == [], "doctor ran"


# --- F2.7 -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("line", HELPS, ids=line_id)
def test_f2_7_help_is_printed_to_standard_output_with_exit_0(box: Box, line: tuple[str, ...]) -> None:
    box.setup()
    before = box.picture()
    ran = run(box, line)
    assert ran.code == 0, ran.said
    assert ran.out.strip() != "" and ran.err == ""
    assert box.picture() == before
    assert box.programs() == [] and box.git_runs() == []


@pytest.mark.parametrize("command", list(TREE), ids=[line_id(c) for c in TREE])
def test_f2_7_h_prints_what_help_prints(box: Box, command: Command) -> None:
    assert run(box, (*command, "-h")).out == run(box, (*command, "--help")).out


def test_f2_7_each_command_has_its_own_help(box: Box) -> None:
    helps = {command: run(box, (*command, "--help")).out for command in TREE}
    assert len(set(helps.values())) == len(TREE)
    for command in OWN + F6S:
        if command:
            assert command[-1] in helps[command]


@pytest.mark.parametrize("line", [("version", "--json", "--help"), ("doctor", "--json", "-h"), ("doctor", "--dir", ".", "--help")], ids=line_id)
def test_f2_7_help_after_other_flags_is_still_help(box: Box, line: tuple[str, ...]) -> None:
    ran = box.run(*line)
    assert ran.code == 0, ran.said
    assert ran.out == box.run(line[0], "--help").out


# --- F2.8 -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("line,f6", EVERY_LINE, ids=[line_id(line) for line, _ in EVERY_LINE])
def test_f2_8_python_m_poisson_labs_behaves_as_the_poisson_script(box: Box, line: tuple[str, ...], f6: bool) -> None:
    box.setup()
    if f6:
        box.as_built()
    script = box.run(*line, form="script")
    module = box.run(*line, form="module")
    called = box.run(*line, form="call")
    assert (module.code, module.out, module.err) == (script.code, script.out, script.err)
    assert (called.code, called.out, called.err) == (script.code, script.out, script.err)
    assert "Traceback" not in script.err


def test_f2_8_on_a_terminal_too(box: Box) -> None:
    script = box.run(form="script", terminal=True)
    module = box.run(form="module", terminal=True)
    assert script.code == 0, script.said
    assert (module.code, module.out, module.err) == (script.code, script.out, script.err)
    assert plain(script.out.splitlines()[0]) == BARS


@pytest.mark.parametrize("form", ["script", "module"])
def test_f2_8_both_read_the_made_up_versions(box: Box, form: str) -> None:
    doc, _ = one_document(box.run("version", "--json", form=form).out)
    assert (doc["poisson_graph"], doc["mcp"]) == (UPSTREAM, MCP)
