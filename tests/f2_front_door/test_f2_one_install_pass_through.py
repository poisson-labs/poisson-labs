"""F2.40 to F2.48: the pass-through. `poisson prove ARGS…` is `poisson-prove ARGS…`: the lab's
process is replaced by the tool's own script from this environment's script folder, and
everything after the tool's word is the tool's.

Each tool is a stand-in script (`f2_one_install.ECHO`) that writes down exactly what it was started
with, so the same file run directly and through the lab can be compared byte for byte.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pytest
from f2_support import FIRST_WORDS, NO_SUCH, RESERVED_COMMANDS, RESERVED_FLAGS, RESULTS_WORD, TREE, Box, no_command

import f2_one_install as s5
from f2_one_install import FLOORS, TOOLS, VERSIONS, WORDS, Script, not_on_3_14, only_on_3_14

pytest_plugins = ("f2_one_install_replaced",)

MARK = "F5MARK"
WORD_LIST = list(WORDS)
SCRIPT_AND_MODULE = ("script", "module")


@pytest.fixture
def tools(box: Box) -> Box:
    """A box with an environment of its own and the five stand-in tools in its script folder."""
    s5.fresh_env(box)
    box.world()
    s5.echo_tools(box)
    return box


def script_of(box: Box, word: str) -> Path:
    return box.env.scripts / WORDS[word]


def handed_over(box: Box, ran: s5.Through, word: str, args: tuple[str, ...]) -> dict[str, Any]:
    """The lab's process was replaced, once, by this environment's script, with these words."""
    assert len(ran.runs) == 1, f"the tool ran {len(ran.runs)} times: {ran.err!r}"
    (run,) = ran.runs
    assert run["tool"] == WORDS[word]
    assert run["argv"][1:] == list(args)
    assert os.path.realpath(run["argv"][0]) == os.path.realpath(script_of(box, word))
    execs = s5.replaced(box)
    assert len(execs) == 1, f"not one os.exec: {execs}"
    file, argv0, *rest = execs[0]
    assert os.path.realpath(file) == os.path.realpath(script_of(box, word)), "not this environment's script"
    assert os.path.basename(argv0) == WORDS[word], "argv[0] is not the script's own name"
    assert rest == list(args)
    assert s5.children(box) == [], "a child process was started"
    assert run["pid"] == ran.pid, "the tool is not the process that was started: it was not replaced"
    return run


# --- F2.40 ----------------------------------------------------------------------------------------

ARGS: dict[str, tuple[str, ...]] = {
    "nothing": (),
    "one letter": ("x",),
    "200 characters": ("a" * 200,),
    "an empty word": ("",),
    "empty words among others": ("", "sweep", "", ""),
    "a word with spaces": ("two words", " leading", "trailing "),
    "equals signs": ("--store=runs", "a=b=c", "="),
    "quotes": ("it's", 'say "hi"', "`tick`", "$HOME", "$(id)", "a;b", "a|b", "*", "~"),
    "text that is not ASCII": ("naïve", "日本語", "🙂", "é" * 200),
    "a line break and a tab": ("line\nbreak", "tab\there"),
    "--help": ("--help",),
    "-h": ("-h",),
    "--version": ("--version",),
    "--json": ("--json",),
    "--dir": ("--dir", "/somewhere/else", "sweep"),
    "--dir=": ("--dir=/somewhere/else",),
    "help": ("help",),
    "doctor": ("doctor",),
    "init": ("init",),
    "the lab's own words, all at once": ("version", "doctor", "mcp", "install", "up", "down", "--yes", "--for", "generic"),
    "another tool's word": ("prove", "trace", "tasks", "break", "graph"),
    "a verb and its options": ("where", "--timings-of", "run-7", "--json", "--", "-x"),
    "many words": tuple(f"w{at}" for at in range(120)),
}


@not_on_3_14
@pytest.mark.parametrize("which", list(ARGS))
@pytest.mark.parametrize("word", WORD_LIST)
def test_f2_40_every_word_after_the_tools_word_reaches_the_tool_byte_for_byte(tools: Box, word: str, which: str) -> None:
    args = ARGS[which]
    ran = s5.through(tools, word, *args)
    handed_over(tools, ran, word, args)
    assert ran.code == 0, ran.err


@not_on_3_14
@pytest.mark.parametrize("word", WORD_LIST)
def test_f2_40_the_tools_word_alone_runs_the_tool_alone(tools: Box, word: str) -> None:
    ran = s5.through(tools, word)
    handed_over(tools, ran, word, ())
    assert ran.out == f"out of {WORDS[word]}: []\n".encode()


@not_on_3_14
@pytest.mark.parametrize("flag", ["--help", "-h", "--version", "--json"])
@pytest.mark.parametrize("word", WORD_LIST)
def test_f2_40_help_version_and_json_after_a_tools_word_are_the_tools(tools: Box, word: str, flag: str) -> None:
    ran = s5.through(tools, word, flag)
    assert ran.out == f'out of {WORDS[word]}: ["{flag}"]\n'.encode(), "the lab answered in the tool's place"
    assert ran.err == b"" and ran.code == 0


@not_on_3_14
def test_f2_40_dir_after_a_tools_word_is_not_the_labs(tools: Box) -> None:
    elsewhere = tools.outside / "elsewhere"
    elsewhere.mkdir()
    ran = s5.through(tools, "prove", "--dir", str(elsewhere), "sweep")
    run = handed_over(tools, ran, "prove", ("--dir", str(elsewhere), "sweep"))
    assert os.path.realpath(run["cwd"]) == os.path.realpath(tools.project), "the lab acted on --dir"
    ran = s5.through(tools, "trace", "--dir", str(tools.project / "not-there"))
    assert ran.code == 0, "a --dir that names no folder is the tool's to judge"


@not_on_3_14
@pytest.mark.parametrize("word", WORD_LIST)
def test_f2_40_the_tool_runs_in_the_folder_the_person_is_in(tools: Box, word: str) -> None:
    ran = s5.through(tools, word, "x", cwd=tools.outside)
    assert os.path.realpath(handed_over(tools, ran, word, ("x",))["cwd"]) == os.path.realpath(tools.outside)


@not_on_3_14
def test_f2_40_trace_import_is_reached_through_trace(tools: Box) -> None:
    # `poisson-trace-import` has no word of its own. (`demo` is a first word now: the keyless
    # demo's own command. The demo wheel still has none.)
    ran = s5.through(tools, "trace", "import", "spans.jsonl")
    handed_over(tools, ran, "trace", ("import", "spans.jsonl"))
    for word in ("trace-import", "import", "labs-demo"):
        gone = tools.run(word)
        assert (gone.code, gone.err) == (2, no_command(word) + "\n")


# --- F2.41 ----------------------------------------------------------------------------------------

CODES = [0, 1, 2, 3, 4, 5, 130, 255]
SAID = {"F5_OUT": "a result\nwith \x1b[31mcolour\x1b[0m and naïve text\n", "F5_ERR": "error: a line on standard error\nnext: another\n"}


@not_on_3_14
@pytest.mark.parametrize("code", CODES)
@pytest.mark.parametrize("word", WORD_LIST)
def test_f2_41_the_output_and_the_exit_code_are_the_tools_own(tools: Box, word: str, code: int) -> None:
    env = {**SAID, "F5_EXIT": str(code)}
    alone = s5.direct(tools, word, "check", "--json", env=env)
    ran = s5.through(tools, word, "check", "--json", env=env)
    assert (ran.code, ran.out, ran.err) == (alone.code, alone.out, alone.err)
    assert ran.code == code
    assert ran.out.endswith(SAID["F5_OUT"].encode()) and ran.err == SAID["F5_ERR"].encode()


@not_on_3_14
@pytest.mark.parametrize("word", WORD_LIST)
def test_f2_41_the_tools_standard_input_is_the_persons(tools: Box, word: str) -> None:
    given = "a line\nand naïve text, and a last line with no end".encode()
    env = {"F5_READ": "1"}
    ran = s5.through(tools, word, "run", env=env, given=given)
    assert ran.runs[0]["stdin"] == given.decode()
    alone = s5.direct(tools, word, "run", env=env, given=given)
    assert (ran.code, ran.out, ran.err) == (alone.code, alone.out, alone.err)


@not_on_3_14
@pytest.mark.parametrize("code", [130, 4, 0])
@pytest.mark.parametrize("word", WORD_LIST)
def test_f2_41_ctrl_c_reaches_the_tool_and_the_exit_is_the_tools(tools: Box, word: str, code: int) -> None:
    ran = s5.through(tools, word, "ui", interrupt=True, env={"F5_INT_EXIT": str(code)})
    assert ran.out.endswith(f"{WORDS[word]} was interrupted\n".encode()), ran.out
    assert ran.code == code and ran.err == b""
    assert ran.runs[0]["pid"] == ran.pid


@not_on_3_14
def test_f2_41_on_a_terminal_the_tool_has_the_terminal(tools: Box) -> None:
    s5.tool_log(tools).unlink(missing_ok=True)
    ran = tools.run("prove", form="script", terminal=True)
    assert ran.code == 0, ran.said
    (run,) = s5.tool_runs(tools)
    assert run["tty"] is True and run["argv"][1:] == []
    assert ran.out == "out of poisson-prove: []\n"


# --- F2.42 ----------------------------------------------------------------------------------------

LAB_MODULES_ALLOWED = {"poisson_labs", "poisson_labs.cli", "poisson_labs.__main__"}
HEAVY = ("mcp", "poisson_graph", "poisson_graph.downstream", "poisson_labs_demo", *s5.TOOL_PACKAGES)


def metadata_reads(box: Box) -> list[str]:
    """Each open of a file of what is installed (a distribution's metadata, the demo, the
    tested-with table) the last run made."""
    held = str(box.harness / "installed")
    return [line for line in box.audit_file.read_text(encoding="utf-8").splitlines() if '"open"' in line and held in line]


@not_on_3_14
@pytest.mark.parametrize("form", ["script", "module", "call"])
@pytest.mark.parametrize("word", WORD_LIST)
def test_f2_42_before_it_hands_over_the_lab_loads_nothing_more_and_reads_nothing(tools: Box, word: str, form: str) -> None:
    before = tools.picture()
    ran = s5.through(tools, word, "sweep", form=form, env={"F2_NO_NETWORK": "1"})
    handed_over(tools, ran, word, ("sweep",))
    loaded = tools.modules()
    assert [name for name in loaded if name.split(".")[0] in HEAVY] == []
    assert {name for name in loaded if name.split(".")[0] == "poisson_labs"} <= LAB_MODULES_ALLOWED
    assert metadata_reads(tools) == [], "the lab read what is installed before handing over"
    assert tools.audit("network") == [] and tools.audit("write") == [] and tools.audit("file") == []
    assert tools.picture() == before


@not_on_3_14
@pytest.mark.parametrize("form", ["script", "module"])
@pytest.mark.parametrize("word", WORD_LIST)
def test_f2_42_the_lab_prints_nothing_of_its_own(tools: Box, word: str, form: str) -> None:
    alone = s5.direct(tools, word, "sweep", "--json")
    ran = s5.through(tools, word, "sweep", "--json", form=form)
    assert (ran.out, ran.err) == (alone.out, alone.err), "the lab added to what the tool printed"
    assert ran.out == f'out of {WORDS[word]}: ["sweep", "--json"]\n'.encode() and ran.err == b""


@not_on_3_14
@pytest.mark.parametrize("word", WORD_LIST)
def test_f2_42_the_environment_reaches_the_tool_unchanged(tools: Box, word: str) -> None:
    person = {"ANTHROPIC_API_KEY": f"sk-ant-{MARK}", "POISSON_PROVE_STORE": "/runs", "NO_COLOR": "", "COLUMNS": "97",
              "F5_MINE": "naïve value", "VIRTUAL_ENV": "/somewhere"}  # fmt: skip
    alone = s5.direct(tools, word, env=person)
    ran = s5.through(tools, word, env=person)
    assert ran.runs[0]["env"] == alone.runs[0]["env"]
    for key, text in person.items():
        assert ran.runs[0]["env"][key] == text


UNHEALTHY: dict[str, dict[str, Any]] = {
    "a tool below its floor": {"tools": {"poisson-prove": "0.0.0.1"}},
    "a tool with a version that cannot be read": {"tools": {"poisson-prove": "banana"}},
    "a tool newer than tested": {"tested": {"poisson-prove": "0.5.1"}},
    "a tool that does not fit": {"needs": {"poisson-prove": ["mcp==1.0.0"]}},
    "a tool with no metadata at all": {"tools": {"poisson-prove": None}},
    "the lab's requirements unreadable": {"requires": ["poisson-prove~=0.5"]},
    "the lab with no metadata": {"lab": False},
    "no demo, no SDK and no downstream package": {"demo": None, "mcp": None, "downstream": False},
}


@not_on_3_14
@pytest.mark.parametrize("which", list(UNHEALTHY))
def test_f2_42_versions_are_doctors_to_check_a_tool_that_is_wrong_still_runs(box: Box, which: str) -> None:
    s5.fresh_env(box)
    box.world(**UNHEALTHY[which])
    s5.echo_tools(box)
    ran = s5.through(box, "prove", "sweep")
    handed_over(box, ran, "prove", ("sweep",))
    assert (ran.code, ran.out, ran.err) == (0, b'out of poisson-prove: ["sweep"]\n', b"")
    assert metadata_reads(box) == []


# --- F2.43 ----------------------------------------------------------------------------------------


@not_on_3_14
@pytest.mark.parametrize("form", ["script", "module"])
@pytest.mark.parametrize("word", WORD_LIST)
def test_f2_43_a_script_earlier_on_path_is_never_the_one_run(tools: Box, word: str, form: str) -> None:
    log = s5.decoys(tools)
    path = os.pathsep.join([str(tools.bin), str(tools.env.scripts)])
    ran = s5.through(tools, word, "--version", form=form, env={"PATH": path})
    handed_over(tools, ran, word, ("--version",))
    assert not log.exists(), "the script found on PATH was run"
    assert b"66.6.6" not in ran.out


@not_on_3_14
@pytest.mark.parametrize("word", WORD_LIST)
def test_f2_43_with_only_a_script_on_path_the_tool_is_not_installed_here(tools: Box, word: str) -> None:
    log = s5.decoys(tools)
    script_of(tools, word).unlink()
    ran = s5.through(tools, word, "--version")
    assert ran.code == 1 and ran.out == b"" and not log.exists()
    assert ran.runs == [] and s5.replaced(tools) == []


# --- F2.44 ----------------------------------------------------------------------------------------


def refused(box: Box, ran: s5.Through, line: str, *, tried: bool = False) -> None:
    """One line on standard error, nothing on standard output, exit 1, and no tool run.
    With `tried`, the script is there and the lab may have tried to start it."""
    assert ran.err.decode() == line + "\n", ran.err
    assert ran.out == b"" and ran.code == 1
    assert ran.runs == [] and s5.children(box) == []
    if not tried:
        assert s5.replaced(box) == []
    assert "Traceback" not in ran.err.decode()


@not_on_3_14
@pytest.mark.parametrize("how", list(s5.MADE_BY))
@pytest.mark.parametrize("word", WORD_LIST)
def test_f2_44_with_the_script_missing_the_line_is_section_5_3s(box: Box, word: str, how: str) -> None:
    installer, receipt, form = s5.MADE_BY[how]
    s5.fresh_env(box, receipt=receipt)
    box.world(installer=installer)
    s5.echo_tools(box)
    script_of(box, word).unlink()
    before = box.picture()
    ran = s5.through(box, word, "sweep", "--json")
    refused(box, ran, s5.through_line("missing", word, form, floor=FLOORS[WORDS[word]]))
    assert box.picture() == before and box.audit("write") == []


@not_on_3_14
def test_f2_44_the_floor_in_the_line_is_read_from_the_labs_metadata(box: Box) -> None:
    s5.fresh_env(box)
    box.world(floors={"poisson-prove": "0.8.8"}, tools={"poisson-prove": None})
    ran = s5.through(box, "prove")
    refused(box, ran, 'poisson: prove is not installed here. run: pip install "poisson-prove>=0.8.8"')


@not_on_3_14
def test_f2_44_the_spec_s_own_line(box: Box) -> None:
    s5.fresh_env(box)
    box.world(floors={"poisson-prove": "0.5.0"}, tools={"poisson-prove": "0.5.2"})
    script_of(box, "prove").unlink()
    refused(box, s5.through(box, "prove"), 'poisson: prove is not installed here. run: pip install "poisson-prove>=0.5.0"')
    box.world(floors={"poisson-prove": "0.5.0"}, tools={"poisson-prove": "0.5.2"}, scripts={"poisson-prove": Script(mode=0o644)})
    refused(box, s5.through(box, "prove"),
            'poisson: prove could not be started. run: pip install --force-reinstall "poisson-prove==0.5.2"', tried=True)  # fmt: skip


NOT_STARTABLE = {"not executable": Script(mode=0o644), "an interpreter line that names nothing": Script(interpreter="/nowhere/f5/python")}


@not_on_3_14
@pytest.mark.parametrize("how", ["INSTALLER says pip", "INSTALLER says uv", "uv's tool receipt"])
@pytest.mark.parametrize("why", list(NOT_STARTABLE))
@pytest.mark.parametrize("word", WORD_LIST)
def test_f2_44_a_script_that_cannot_be_started(box: Box, word: str, why: str, how: str) -> None:
    installer, receipt, form = s5.MADE_BY[how]
    name = WORDS[word]
    s5.fresh_env(box, receipt=receipt)
    box.world(installer=installer, scripts={name: NOT_STARTABLE[why]})
    found = "0.7.4" if word == "graph" else VERSIONS[name]
    refused(box, s5.through(box, word, "sweep"), s5.through_line("no_start", word, form, found=found), tried=True)


@not_on_3_14
def test_f2_44_when_the_installed_version_cannot_be_read_the_command_names_the_floor(box: Box) -> None:
    s5.fresh_env(box)
    box.world(tools={"poisson-prove": None})
    script = script_of(box, "prove")
    script.write_text("#!/bin/sh\necho ran\n", encoding="utf-8")
    script.chmod(0o644)
    refused(box, s5.through(box, "prove"), s5.through_line("no_start", "prove", floor=FLOORS["poisson-prove"]), tried=True)


@not_on_3_14
@pytest.mark.parametrize("word", ["trace", "tasks"])
def test_f2_44_on_3_11_to_3_13_a_marked_tool_that_is_missing_is_just_not_installed(box: Box, word: str) -> None:
    s5.fresh_env(box)
    box.world(tools={WORDS[word]: None}, markers=s5.TWO_MARKED)
    refused(box, s5.through(box, word), s5.through_line("missing", word, floor=FLOORS[WORDS[word]]))


@only_on_3_14
@pytest.mark.parametrize("how", list(s5.MADE_BY))
@pytest.mark.parametrize("word", ["trace", "tasks"])
def test_f2_44_on_3_14_a_tool_left_out_by_its_marker_says_which_python_it_needs(box: Box, word: str, how: str) -> None:
    installer, receipt, form = s5.MADE_BY[how]
    s5.fresh_env(box, receipt=receipt)
    box.world(installer=installer, tools={WORDS[word]: None}, markers=s5.TWO_MARKED)
    refused(box, s5.through(box, word, "where"), s5.through_line("wrong_python", word, form))


@only_on_3_14
def test_f2_44_on_3_14_a_tool_that_is_not_marked_is_just_not_installed(box: Box) -> None:
    s5.fresh_env(box)
    box.world(tools={"poisson-prove": None, "poisson-trace": None}, markers=())
    refused(box, s5.through(box, "prove"), s5.through_line("missing", "prove", floor=FLOORS["poisson-prove"]))
    refused(box, s5.through(box, "trace"), s5.through_line("missing", "trace", floor=FLOORS["poisson-trace"]))


# --- F2.45 ----------------------------------------------------------------------------------------


def test_f2_45_the_five_tool_words_are_first_words_of_the_tree() -> None:
    assert set(WORDS) <= set(FIRST_WORDS)
    assert list(FIRST_WORDS) == sorted(FIRST_WORDS)
    assert set(FIRST_WORDS) == {command[0] for command in TREE if command} | set(WORDS) | {RESULTS_WORD}
    for word in ("break", "doctor", "down", "graph", "mcp", "prove", "tasks", "trace", "up", "version"):
        assert word in FIRST_WORDS


def test_f2_45_no_tool_word_is_a_reserved_name_or_a_word_of_another_stage() -> None:
    # `look` reads the keyless demo; `init`, `setup` and `approve` are setup's. None of them, and
    # no reserved name, is a tool word.
    assert not set(WORDS) & set(RESERVED_COMMANDS)
    assert not set(WORDS) & {"up", "down", "approve", "init", "setup", "login", "logout", "github", "open", "look", "help"}
    assert not {f"--{word}" for word in WORDS} & (set(RESERVED_FLAGS) | set().union(*TREE.values()))
    assert not [command for command in TREE if command and command[0] in WORDS]


@not_on_3_14
@pytest.mark.parametrize("word", ["proove", "frobnicate", "login", "chat", "serve"])
def test_f2_45_the_line_for_an_unknown_word_lists_the_tool_words_with_the_others(tools: Box, word: str) -> None:
    ran = tools.run(word)
    assert (ran.code, ran.out) == (2, "")
    assert ran.err == no_command(word) + "\n"
    listed = ran.err.strip().split("the commands are: ")[1].split(", ")
    assert listed == sorted(listed) == list(FIRST_WORDS)
    assert set(WORDS) <= set(listed)
    assert s5.tool_runs(tools) == []


@not_on_3_14
def test_f2_45_on_main_today_the_line_is_the_specs(tools: Box) -> None:
    # The line as this version prints it, written out whole: the lab's thirteen first words (`demo`
    # among them), the five tool words and `results`, in alphabetical order.
    wanted = "approve, break, demo, doctor, down, github, graph, init, look, mcp, open, pin, prove, results, setup, tasks, trace, up, version"
    assert wanted == ", ".join(sorted([*{command[0] for command in TREE if command}, "break", "graph", "prove", "results", "tasks", "trace"]))
    assert tools.run("proove").err == f'poisson: no command "proove" in this version. the commands are: {wanted}\n'
    assert NO_SUCH == f"poisson: no such command. the commands are: {wanted}"
    assert tools.run("PROVE").err == NO_SUCH + "\n"


PREFIXES = ["prov", "trac", "grap", "upstrea", "p", "pro", "t", "tr", "tas", "task", "b", "brea", "g", "gra", "u", "up-stream",
            "proves", "traces", "breaks", "poisson-prove", "poisson-trace", "poisson-graph", "prove-", "graphs",
            "upstream", "poisson-upstream"]  # fmt: skip
ALIKE = ["Prove", "PROVE", "Trace", "TASKS", "Break", "Graph", "prove ", " prove", "prove\n"]


@not_on_3_14
@pytest.mark.parametrize("word", [*PREFIXES, *ALIKE], ids=repr)
def test_f2_45_nothing_is_matched_by_prefix_or_likeness(tools: Box, word: str) -> None:
    before = tools.picture()
    ran = tools.run(word, "--version")
    assert (ran.code, ran.out) == (2, ""), ran.said
    assert ran.err in (no_command(word) + "\n", NO_SUCH + "\n")
    assert s5.tool_runs(tools) == [] and s5.replaced(tools) == [], "a tool was run"
    assert tools.picture() == before


@not_on_3_14
@pytest.mark.parametrize("flag", ["--prove", "--trace", "-p", "--graph"])
def test_f2_45_no_tool_word_is_a_flag(tools: Box, flag: str) -> None:
    for line in ((flag,), ("doctor", flag), ("version", flag)):
        ran = tools.run(*line)
        assert ran.code == 2 and s5.tool_runs(tools) == []


# --- F2.46 ----------------------------------------------------------------------------------------

VERBS = sorted({verb for verbs in s5.TOOL_VERBS.values() for verb in verbs})


def test_f2_46_the_list_of_verbs_is_the_five_tools_own() -> None:
    assert {name: len(verbs) for name, verbs in s5.TOOL_VERBS.items()} == {
        "poisson-prove": 11, "poisson-trace": 12, "poisson-break": 8, "poisson-tasks": 7, "poisson-graph": 2}  # fmt: skip
    assert set(s5.TOOL_VERBS) == set(TOOLS)
    assert not set(VERBS) & set(WORDS), "a tool's verb is another tool's word"


@not_on_3_14
@pytest.mark.parametrize("verb", VERBS)
def test_f2_46_no_tools_verb_is_a_top_level_word_of_the_labs(tools: Box, verb: str) -> None:
    own = verb in FIRST_WORDS
    for line in ((verb, "--help"), (verb,), (verb, "x", "--json")):
        if own and line != (verb, "--help"):
            continue  # the lab's own command of that name: its help is enough to show whose it is
        ran = tools.run(*line)
        assert s5.tool_runs(tools) == [] and s5.replaced(tools) == [], f"poisson {verb} ran a tool"
        if not own:
            assert (ran.code, ran.out, ran.err) == (2, "", no_command(verb) + "\n")


@not_on_3_14
def test_f2_46_poisson_init_is_never_proves_init(tools: Box) -> None:
    ran = tools.run("init", "--help")
    assert s5.tool_runs(tools) == [] and s5.replaced(tools) == []
    assert "out of poisson-" not in ran.said
    via = s5.through(tools, "prove", "init")
    handed_over(tools, via, "prove", ("init",))


# --- F2.47 ----------------------------------------------------------------------------------------


@not_on_3_14
@pytest.mark.parametrize("flag", ["--help", "-h"])
def test_f2_47_the_help_of_poisson_holds_one_line_for_each_tool_word_in_order(tools: Box, flag: str) -> None:
    import re

    ran = tools.run(flag)
    assert ran.code == 0, ran.said
    lines = ran.out.splitlines()
    at = []
    for word in WORD_LIST:
        found = [number for number, line in enumerate(lines) if re.fullmatch(s5.help_line(word).strip("^$"), line)]
        assert len(found) == 1, f"not one line for {word}:\n{ran.out}"
        at.append(found[0])
    assert at == list(range(at[0], at[0] + 5)), "the five lines are not together, in order"
    starts = {lines[number].index(s5.PRODUCT[WORDS[word]] + "'s own") for number, word in zip(at, WORD_LIST)}
    assert len(starts) == 1, "the five lines do not line up"
    assert s5.tool_runs(tools) == []


@not_on_3_14
def test_f2_47_the_spec_s_own_help_line(tools: Box) -> None:
    assert "  poisson prove …      Prove's own commands (poisson-prove)" in tools.run("--help").out.splitlines()


@not_on_3_14
def test_f2_47_every_tool_word_the_help_and_the_error_name_is_routed(tools: Box) -> None:
    import re

    named = set(re.findall(r"poisson ([a-z-]+) …", tools.run("--help").out))
    named |= set(tools.run("frobnicate").err.strip().split("are: ")[1].split(", ")) & set(WORDS)
    assert named == set(WORDS)
    for word in sorted(named):
        handed_over(tools, s5.through(tools, word, "x"), word, ("x",))


@not_on_3_14
@pytest.mark.parametrize("command", [("version",), ("doctor",), ("up",), ("down",)])
def test_f2_47_no_other_commands_help_names_a_tool_word_as_a_command(tools: Box, command: tuple[str, ...]) -> None:
    import re

    assert re.findall(r"poisson (prove|trace|tasks|break|graph)\b", tools.run(*command, "--help").out) == []


# --- F2.48 ----------------------------------------------------------------------------------------

CASES = ["nothing", "an empty word", "a word with spaces", "quotes", "text that is not ASCII", "--help", "--version",
         "--dir", "doctor", "init"]  # fmt: skip


def same(script: s5.Through, module: s5.Through) -> None:
    assert (module.code, module.out, module.err) == (script.code, script.out, script.err)
    assert [(run["argv"][1:], run["env"], run["cwd"]) for run in module.runs] == [
        (run["argv"][1:], run["env"], run["cwd"]) for run in script.runs]  # fmt: skip


@not_on_3_14
@pytest.mark.parametrize("which", CASES)
@pytest.mark.parametrize("word", WORD_LIST)
def test_f2_48_python_m_poisson_labs_hands_over_as_the_script_does(tools: Box, word: str, which: str) -> None:
    env = {**SAID, "F5_EXIT": "4"}
    script = s5.through(tools, word, *ARGS[which], form="script", env=env)
    module = s5.through(tools, word, *ARGS[which], form="module", env=env)
    handed_over(tools, module, word, ARGS[which])
    same(script, module)
    assert module.code == 4


@not_on_3_14
@pytest.mark.parametrize("word", WORD_LIST)
def test_f2_48_python_m_poisson_labs_passes_standard_input_and_ctrl_c(tools: Box, word: str) -> None:
    given = b"what the person typed\n"
    module = s5.through(tools, word, form="module", env={"F5_READ": "1"}, given=given)
    assert module.runs[0]["stdin"] == given.decode()
    stopped = s5.through(tools, word, form="module", interrupt=True, env={"F5_INT_EXIT": "4"})
    assert stopped.code == 4 and stopped.runs[0]["pid"] == stopped.pid


@not_on_3_14
@pytest.mark.parametrize("why", ["missing", "not executable"])
@pytest.mark.parametrize("word", WORD_LIST)
def test_f2_48_python_m_poisson_labs_refuses_as_the_script_does(box: Box, word: str, why: str) -> None:
    s5.fresh_env(box)
    name = WORDS[word]
    box.world(scripts={name: Script(there=False) if why == "missing" else Script(mode=0o644)})
    script = s5.through(box, word, "sweep", form="script")
    module = s5.through(box, word, "sweep", form="module")
    same(script, module)
    assert module.code == 1 and module.out == b"" and module.err.startswith(f"poisson: {word} ".encode())
    assert module.runs == [] and s5.children(box) == []


@not_on_3_14
@pytest.mark.parametrize("word", ["prov", "Prove", "sweep"])
def test_f2_48_python_m_poisson_labs_matches_nothing_by_prefix_either(tools: Box, word: str) -> None:
    script, module = tools.run(word, form="script"), tools.run(word, form="module")
    assert (module.code, module.out, module.err) == (script.code, script.out, script.err) == (2, "", script.err)
    assert s5.tool_runs(tools) == []
