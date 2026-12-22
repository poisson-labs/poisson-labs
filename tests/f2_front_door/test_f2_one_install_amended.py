"""The tests that replace the frozen tests of F2 the one install changes: the five tool words in
the tree, the tool fields of `doctor --json`, the keys of `version --json`, and the programs
`doctor` starts. `f2_one_install_replaced.py` lists the replaced tests and takes them out of a
run.
"""

from __future__ import annotations

import os
from typing import Any

import pytest
from f2_support import (
    ACCEPTED_AT,
    COMMANDS,
    DOCTOR_KEYS,
    DOCTOR_SCHEMA,
    FIRST_WORDS,
    GIT,
    MCP,
    NO_SUCH,
    READY,
    RESULTS_WORD,
    SCENES,
    TREE,
    UPSTREAM,
    VERSION_KEYS,
    VERSION_SCHEMA,
    WORLDS,
    Box,
    lab_version,
    no_command,
    one_document,
    python_version,
    value,
)

import f2_one_install as s5
import f2_one_install_replaced as out
from f2_one_install import FLOORS, TOOLS, VERSIONS, not_on_3_14

pytest_plugins = ("f2_one_install_replaced",)

STOPPED = {"state": "stopped", "address": None, "started_at": None, "contract": None, "version": None}
FROZEN_FILES = ("test_f2_tree.py", "test_f2_version.py", "test_f2_doctor.py", "test_f2_output.py", "test_f2_up_down.py",
                "test_f2_doctor_and_help.py")  # fmt: skip
EVERY = sorted([["git", "version"], *([name, "--version"] for name in TOOLS)])


def started(box: Box) -> list[list[str]]:
    return sorted([os.path.basename(argv[0]), *argv[1:]] for argv in box.programs())


def healthy_tools(upstream: str | None = UPSTREAM) -> dict[str, Any]:
    versions = {**VERSIONS, s5.UPSTREAM: upstream}
    return {name: s5.tool_entry(versions[name], FLOORS[name], versions[name]) for name in TOOLS}
STAGE_5_FIELDS = ("tools", "demo", "installer")


def test_f2_stage_5_every_listed_test_is_still_in_the_frozen_files() -> None:
    if not set(FROZEN_FILES) <= out.LOOKED:
        pytest.skip("the frozen files are not in this run; run the folder")
    assert out.FOUND == set(out.SUPERSEDED), sorted(set(out.SUPERSEDED) - out.FOUND)


def test_f2_stage_5_every_listed_test_has_its_replacement_here() -> None:
    here = {name for name in globals() if name.startswith("test_")}
    wanted = {told.split("::")[1] for told in out.SUPERSEDED.values()}
    assert wanted <= here, sorted(wanted - here)


def test_f2_1_the_tree_is_the_tree_as_built_and_the_five_tool_words() -> None:
    """F2.1 as F2.45 amends it. The commands the lab runs itself are the shared tree's; the five
    tool words are first words beside them, each taking any words after it, so none has a row of
    flags. `results` is a first word too, with two forms and no flag."""
    assert COMMANDS == (("version",), ("doctor",), ("up",), ("down",), ("init",), ("setup",), ("approve",),
                        ("github", "setup"), ("github", "run"), ("open",), ("demo",), ("look",), ("pin", "verify"), ("mcp",), ("mcp", "install"))  # fmt: skip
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
    assert tuple(sorted({command[0] for command in COMMANDS} | set(s5.WORDS) | {RESULTS_WORD})) == FIRST_WORDS
    assert [command for command in COMMANDS if len(command) > 1] == [("github", "setup"), ("github", "run"), ("pin", "verify"), ("mcp", "install")]
    assert not [command for command in TREE if command and command[0] in s5.WORDS]


@not_on_3_14
def test_f2_9_json_is_one_document_with_schema_first_and_the_ten_keys(box: Box) -> None:
    ran = box.run("version", "--json")
    assert ran.code == 0, ran.said
    doc, keys = one_document(ran.out)
    assert keys[0] == "schema"
    assert sorted(keys) == sorted(VERSION_KEYS) and len(keys) == 10
    assert doc == {
        "schema": VERSION_SCHEMA,
        "poisson_labs": lab_version(),
        "poisson_graph": UPSTREAM,
        "mcp": MCP,
        "python": python_version(),
        "poisson_prove": VERSIONS["poisson-prove"],
        "poisson_trace": VERSIONS["poisson-trace"],
        "poisson_tasks": VERSIONS["poisson-tasks"],
        "poisson_break": VERSIONS["poisson-break"],
        "poisson_labs_demo": s5.DEMO_VERSION,
    }
    assert ran.err == ""


@not_on_3_14
@pytest.mark.parametrize("json_flag", [(), ("--json",)], ids=["the screen", "--json"])
@pytest.mark.parametrize("scene", list(SCENES))
def test_f2_13_doctor_starts_git_version_and_the_five_version_commands_with_no_shell(
    box: Box, scene: str, json_flag: tuple[str, ...]
) -> None:
    make, _ = SCENES[scene]
    make(box)
    has_git = (box.bin / "git").exists()
    ran = box.doctor(*json_flag)
    assert ran.code == 0, ran.said
    for argv in box.programs():
        assert len(argv) == 2 and argv[1] in ("version", "--version"), f"not an argument list of two words: {argv}"
    assert [argv for argv in started(box) if has_git or argv[0] != "git"] == (
        EVERY if has_git else [argv for argv in EVERY if argv[0] != "git"])  # fmt: skip
    assert box.git_runs() == (["version"] if has_git else [])
    assert not [e for e in box.audit("program") if e["event"] in ("os.system", "os.fork", "os.forkpty", "pty.spawn")]


@not_on_3_14
@pytest.mark.parametrize("line", [("doctor",), ("doctor", "--json"), ("doctor", "--dir", ".")], ids=" ".join)
@pytest.mark.parametrize("world", ["everything installed", "nothing installed"])
def test_f2_20_doctor_starts_git_version_and_the_version_commands_and_opens_no_connection(
    box: Box, world: str, line: tuple[str, ...]
) -> None:
    box.world(**WORLDS[world][0])
    SCENES["installed"][0](box)
    ran = box.run(*line, env={"F2_NO_NETWORK": "1"})
    assert ran.code in (0, 1), ran.said
    assert box.audit("network") == []
    wanted = EVERY if world == "everything installed" else [argv for argv in EVERY if argv[0] != s5.UPSTREAM]
    assert started(box) == wanted
    assert box.git_runs() == ["version"]


@not_on_3_14
def test_f2_16_every_fact_of_the_screen_is_a_field_at_stage_5(box: Box) -> None:
    SCENES["installed"][0](box)
    doc = box.facts()
    doc["repos"] = sorted(doc["repos"], key=lambda repo: repo["name"])
    assert doc == {
        "schema": DOCTOR_SCHEMA,
        "ready": True,
        "poisson_labs": lab_version(),
        "python": python_version(),
        "poisson_graph": UPSTREAM,
        "downstream": True,
        "mcp": MCP,
        "git": GIT,
        "server": STOPPED,
        "folder": "~/work/cs-agents",
        "poisson_toml": "found",
        "system": "cs-agents",
        "here": "cs-agents",
        "repos": [
            {"name": "booking-service", "folder_missing": False},
            {"name": "pricing-service", "folder_missing": False},
        ],
        "accepted_at": ACCEPTED_AT,
        "changed_since": False,
        "recorded_runs": True,
        "coding_agents": {"claude-code": True, "cursor": True, "codex": True},
        "other_poisson_first": False,
        "tools": healthy_tools(),
        "demo": {"version": s5.DEMO_VERSION, "needs": s5.DEMO_VERSION, "state": "ok", "system": s5.DEMO_SYSTEM},
        "installer": "pip",
    }


@not_on_3_14
def test_f2_16_what_is_not_known_is_null_at_stage_5(box: Box) -> None:
    box.world(upstream=None, mcp=None, tools={name: None for name in TOOLS[:4]}, demo=None, installer=None)
    box.git(None)
    assert box.facts() == {
        "schema": DOCTOR_SCHEMA,
        "ready": False,
        "poisson_labs": lab_version(),
        "python": python_version(),
        "poisson_graph": None,
        "downstream": False,
        "mcp": None,
        "git": None,
        "server": STOPPED,
        "folder": "~/work/cs-agents",
        "poisson_toml": "not_found",
        "system": None,
        "here": None,
        "repos": [],
        "accepted_at": None,
        "changed_since": None,
        "recorded_runs": False,
        "coding_agents": {"claude-code": False, "cursor": False, "codex": False},
        "other_poisson_first": False,
        "tools": {name: s5.tool_entry(None, FLOORS[name], s5.above(FLOORS[name]), "missing",
                                      next=s5.tool_next("missing", name=name, floor=FLOORS[name])) for name in TOOLS},
        "demo": {"version": None, "needs": s5.DEMO_VERSION, "state": "missing", "system": None},
        "installer": "other",
    }  # fmt: skip


def test_f2_s3_up_and_down_are_still_in_the_tree_with_their_flags() -> None:
    assert ("up",) in COMMANDS and ("down",) in COMMANDS
    assert TREE[("up",)] == {"--port", "--foreground"}
    assert TREE[("down",)] == frozenset()
    assert {"doctor", "down", "mcp", "up", "version"} <= set(FIRST_WORDS)


@not_on_3_14
@pytest.mark.parametrize("word", ["frobnicate", "login", "serve"])
def test_f2_s3_the_line_for_a_word_outside_the_tree_names_every_first_word(box: Box, word: str) -> None:
    ran = box.run(word)
    assert (ran.code, ran.out) == (2, "")
    assert ran.err == f'poisson: no command "{word}" in this version. the commands are: {", ".join(FIRST_WORDS)}\n'
    assert ran.err == no_command(word) + "\n"


@not_on_3_14
def test_f2_s3_a_word_that_is_not_shown_gets_the_same_words(box: Box) -> None:
    ran = box.run("UP")
    assert (ran.code, ran.out) == (2, "")
    assert ran.err == f"poisson: no such command. the commands are: {', '.join(FIRST_WORDS)}\n" == NO_SUCH + "\n"


@not_on_3_14
def test_f2_s3_doctor_json_has_22_fields_with_server_after_git(box: Box) -> None:
    SCENES["installed"][0](box)
    doc, keys = one_document(box.doctor("--json").out)
    assert keys[0] == "schema" and len(keys) == len(set(keys)) == 22
    assert sorted(keys) == sorted(DOCTOR_KEYS) and keys[keys.index("git") + 1] == "server"
    assert keys[-3:] == list(s5.ADDED_KEYS)
    assert list(doc["server"]) == ["state", "address", "started_at", "contract", "version"]
    assert doc["server"] == STOPPED


@not_on_3_14
def test_f2_s3_the_ready_screen_has_seventeen_lines(box: Box) -> None:
    SCENES["installed"][0](box)
    ran = box.doctor()
    labelled = [line for line in ran.out.splitlines() if line.strip() and line != READY]
    assert len(labelled) == 17, ran.out
    assert value(ran.out, "git") == GIT
    assert ran.out.splitlines()[-1] == READY


@not_on_3_14
def test_f2_s3_with_no_address_file_doctor_opens_no_connection_and_starts_git_and_the_version_commands(box: Box) -> None:
    SCENES["installed"][0](box)
    before = box.picture()
    for flags in ((), ("--json",)):
        ran = box.doctor(*flags, env={"F2_NO_NETWORK": "1"})
        assert ran.code == 0, ran.said
        assert box.audit("network") == [] and box.audit("write") == [] and box.audit("file") == []
        assert started(box) == EVERY
    assert box.picture() == before
    assert not (box.home / ".poisson").exists(), "doctor made the server's home folder"


@not_on_3_14
def test_f2b_7_a_record_of_a_newer_version_is_not_ready_in_the_installers_form(box: Box) -> None:
    """The frozen test's `through F7 as built` case, in the installer's form: the frozen line
    said `pip` whatever installed the environment. Nothing is made up, so the form is this
    Python's own."""
    box.setup()
    box.register()
    box.record_file.write_text('{"schema": "poisson.lab.registration/2", "here": "cs-agents"}', encoding="utf-8")
    box.as_built()
    ran = box.doctor()
    assert value(ran.out, "this checkout") == "the record was written by a newer poisson-labs"
    assert ran.code == 0, ran.said
    assert ran.out.splitlines()[-1] == "not ready  " + s5.step("newer", s5.real_form())
    assert one_document(box.doctor("--json").out)[0]["ready"] is False


@not_on_3_14
def test_f2b_7_with_f7_not_importable_doctor_still_reads_the_record_at_stage_5(box: Box) -> None:
    SCENES["installed"][0](box)
    whole = box.facts()
    box.world(downstream=False)
    ran = box.doctor()
    assert ran.code == 1 and "Traceback" not in ran.err
    assert value(ran.out, "this checkout") == "cs-agents · other repos here: booking-service, pricing-service"
    assert box.facts() == {**whole, "downstream": False, "ready": False}
    box.world(upstream=None, mcp=None)
    gone = s5.tool_entry(None, FLOORS[s5.UPSTREAM], s5.above(FLOORS[s5.UPSTREAM]), "missing",
                         next=s5.tool_next("missing", name=s5.UPSTREAM, floor=FLOORS[s5.UPSTREAM]))
    assert box.facts() == {**whole, "poisson_graph": None, "downstream": False, "mcp": None, "ready": False,
                           "tools": {**whole["tools"], s5.UPSTREAM: gone}}  # fmt: skip


@not_on_3_14
def test_f2b_7_as_built_doctor_reads_the_record_through_f7_at_stage_5(box: Box) -> None:
    """The real F7 and the real packages: the same facts of the folder as with the stand-in.
    What is installed is this Python's own, so the three one-install fields are set aside."""
    SCENES["installed"][0](box)
    made_up = box.facts()
    box.as_built()
    ran = box.doctor()
    assert ran.code == 0, ran.said
    assert ran.lines[-1] == READY
    real = box.facts()
    assert real["accepted_at"] == ACCEPTED_AT and real["downstream"] is True
    for key in ("poisson_graph", "mcp"):
        assert real.pop(key) is not None and made_up.pop(key)
    for key in STAGE_5_FIELDS:
        assert key in real
        real.pop(key), made_up.pop(key)
    assert real == made_up
    assert "poisson_labs.downstream" in box.modules()


@not_on_3_14
def test_f2b_8_with_no_setup_file_the_lines_about_it_are_left_out_at_stage_5(box: Box) -> None:
    box.client("claude-code")
    screen = box.doctor().out
    labels = [line.split("  ")[0] for line in screen.splitlines() if line and not line.startswith("not ready")]
    assert labels == ["poisson labs", "python", "poisson-graph", "poisson-prove", "poisson-trace", "poisson-tasks",
                      "poisson-break", "the demo", "mcp sdk", "git", "local server", "this folder", "poisson.toml",
                      "coding agents"]  # fmt: skip
    assert "claude-code: poisson added (.mcp.json)" in value(screen, "coding agents")
