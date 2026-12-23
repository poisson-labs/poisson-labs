"""F2.23 to F2.39: `poisson doctor` with the five tools and the demo.

What is installed is made up for every test (`f2_one_install.fill`): the five tools, the demo, the
lab's own requirements and its tested-with table, and a stand-in for each tool's script. Nothing
here needs a real tool, and nothing depends on what this machine has.
"""

from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Any

import pytest
from f2_support import (
    CLIENTS,
    DOCTOR_KEYS,
    DOCTOR_SCHEMA,
    MCP,
    NOT_READY,
    READY,
    SCENES,
    UPSTREAM,
    Box,
    ends_ready,
    lab_version,
    last_line,
    one_document,
    plain,
    value,
)

import f2_one_install as s5
from f2_one_install import DEMO, FLOORS, TOOLS, VERSIONS, Demo, Script, not_on_3_14, only_on_3_14

pytest_plugins = ("f2_one_install_replaced",)

MARK = "F5MARK"
PROVE, TRACE, TASKS, BREAK = TOOLS[:4]
UP = s5.UPSTREAM
#: The lab's own install command carries `--pre` while the lab is a pre-release.
PRE = " --pre" if s5.LAB_PRE else ""
#: The screen's labels on the installed scene, top to bottom, the local server's line among them.
ALL_LABELS = [
    "poisson labs", "python", "poisson-graph", "poisson-prove", "poisson-trace", "poisson-tasks",
    "poisson-break", "the demo", "mcp sdk", "git", "local server", "this folder", "poisson.toml",
    "this checkout", "accepted", "recorded runs", "coding agents",
]  # fmt: skip
NEW_LABELS = ["poisson-prove", "poisson-trace", "poisson-tasks", "poisson-break", "the demo"]


def installed(name: str) -> str:
    return UPSTREAM if name == UP else VERSIONS[name]


def labels(screen: str) -> list[str]:
    return [line[:18].rstrip() for line in plain(screen).splitlines() if line.strip() and line[:1] != " "
            and not line.startswith(("ready", NOT_READY))]  # fmt: skip


def tool_line(screen: str, name: str) -> str:
    """A tool's value on the screen. Graph's `downstream:` part is set aside."""
    said = value(screen, name)
    if name == UP:
        parts = re.split(r"\s{2,}", said)
        assert parts[-1] in ("downstream: yes", "downstream: no"), said
        return "   ".join(parts[:-1])
    return said


def facts(box: Box, *args: str, **how: Any) -> dict[str, Any]:
    doc, _ = one_document(box.doctor("--json", *args, **how).out)
    return doc


def with_tool(name: str, version: str | None) -> dict[str, Any]:
    """The arguments that install one tool at a version."""
    return {"upstream": version} if name == UP else {"tools": {name: version}}


# --- F2.23 ----------------------------------------------------------------------------------------


@not_on_3_14
def test_f2_23_the_screen_holds_section_4_1s_lines_in_order(box: Box) -> None:
    SCENES["installed"][0](box)
    ran = box.doctor()
    assert ran.code == 0, ran.said
    assert labels(ran.out) == ALL_LABELS
    assert ran.out.splitlines()[-1] == READY and ran.err == ""


@not_on_3_14
def test_f2_23_the_five_new_lines_come_after_poisson_graph_and_before_mcp_sdk(box: Box) -> None:
    SCENES["installed"][0](box)
    held = labels(box.doctor().out)
    at = held.index("poisson-graph")
    assert held[at + 1 : at + 6] == NEW_LABELS
    assert held[at + 6] == "mcp sdk"


@not_on_3_14
@pytest.mark.parametrize("scene", list(SCENES))
def test_f2_23_the_five_lines_are_there_whatever_the_folder_holds(box: Box, scene: str) -> None:
    SCENES[scene][0](box)
    ran = box.doctor()
    assert ran.code == 0, ran.said
    held = labels(ran.out)
    assert [label for label in held if label in NEW_LABELS] == NEW_LABELS
    assert held[: held.index("this folder")] == ALL_LABELS[: ALL_LABELS.index("this folder")]


@not_on_3_14
def test_f2_23_healthy_each_new_line_is_the_version_and_nothing_more(box: Box) -> None:
    SCENES["installed"][0](box)
    ran = box.doctor()
    for name in TOOLS[:4]:
        assert value(ran.out, name) == VERSIONS[name]
    assert value(ran.out, "the demo") == f"{s5.DEMO_VERSION} · {s5.DEMO_SYSTEM}, every recorded reply present"


@not_on_3_14
def test_f2_23_stage_1s_lines_keep_their_words(box: Box) -> None:
    SCENES["installed"][0](box)
    ran = box.doctor()
    assert value(ran.out, "poisson labs") == lab_version()
    assert value(ran.out, "python") == s5.python_version()
    assert re.split(r"\s{2,}", value(ran.out, "poisson-graph")) == [UPSTREAM, "downstream: yes"]
    assert value(ran.out, "mcp sdk") == MCP
    assert value(ran.out, "this folder") == "~/work/cs-agents"
    assert value(ran.out, "poisson.toml") == "found · system cs-agents"
    assert value(ran.out, "this checkout") == "cs-agents · other repos here: booking-service, pricing-service"
    assert value(ran.out, "recorded runs").startswith("found")
    assert value(ran.out, "coding agents").startswith("claude-code: poisson added (.mcp.json)")


@not_on_3_14
def test_f2_23_every_label_is_padded_to_18_columns_with_two_spaces_or_more(box: Box) -> None:
    SCENES["installed"][0](box)
    for line in plain(box.doctor().out).splitlines():
        if line.strip() and not line.startswith(("ready", NOT_READY)):
            label = line[:18]
            assert label.endswith("  ") and line[18] != " ", line
            assert label.rstrip() in ALL_LABELS, line


# --- F2.24 ----------------------------------------------------------------------------------------


def check_tool(box: Box, name: str, state: str, said: str, *, version: str | None, floor: str | None = None,
               tested: str | None = None, unchecked: list[str] | None = None) -> None:  # fmt: skip
    """One tool's line on the screen to the character, and the same facts in `--json`."""
    ran = box.doctor()
    assert tool_line(ran.out, name) == said, ran.out
    assert ran.code == (1 if state in s5.FAILING else 0), ran.said
    held = facts(box)["tools"][name]
    assert list(held) == s5.TOOL_KEYS
    assert held["state"] == state
    assert held["version"] == version
    assert held["floor"] == (FLOORS[name] if floor is None else floor)
    if tested is not None:
        assert held["tested"] == tested
    assert held["unchecked"] == (unchecked or [])
    # The tool's own entry says whether it is ready, and holds its one command when it is not.
    assert held["ready"] is (state in s5.READY_STATES)
    if held["ready"]:
        assert held["next"] is None
    elif state == s5.NOT_SET_UP:
        assert held["next"] == s5.TASKS_SET_UP
    # Graph missing: the screen keeps the older step; the entry holds the tool's own.
    elif (name, state) == (UP, "missing"):
        assert held["next"] == s5.tool_next("missing", name=UP, floor=held["floor"])
    else:
        assert isinstance(held["next"], str) and last_line(ran.out).endswith(f" run: {held['next']}"), (held, ran.out)


@not_on_3_14
@pytest.mark.parametrize("name", TOOLS)
def test_f2_24_ok(box: Box, name: str) -> None:
    check_tool(box, name, "ok", s5.tool_value("ok", name, found=installed(name)), version=installed(name),
               tested=installed(name))  # fmt: skip


@not_on_3_14
@pytest.mark.parametrize("name", TOOLS)
def test_f2_24_ok_at_the_floor_and_at_the_tested_version(box: Box, name: str) -> None:
    box.world(**with_tool(name, FLOORS[name]), tested={name: FLOORS[name]})
    check_tool(box, name, "ok", FLOORS[name], version=FLOORS[name], tested=FLOORS[name])


@not_on_3_14
@pytest.mark.parametrize("name", TOOLS)
def test_f2_24_newer_than_tested(box: Box, name: str) -> None:
    tested = FLOORS[name]
    box.world(tested={name: tested})
    said = s5.tool_value("newer_than_tested", name, found=installed(name), tested=tested)
    check_tool(box, name, "newer_than_tested", said, version=installed(name), tested=tested)
    assert box.doctor().code == 0


@not_on_3_14
@pytest.mark.parametrize("name", TOOLS[:4])
def test_f2_24_missing(box: Box, name: str) -> None:
    box.world(tools={name: None})
    check_tool(box, name, "missing", s5.tool_value("missing", name, floor=FLOORS[name]), version=None)


@not_on_3_14
def test_f2_24_graph_missing_keeps_stage_1s_line(box: Box) -> None:
    # Graph missing is the older failure, with the older words of `test_f2_doctor.py`.
    box.world(upstream=None)
    ran = box.doctor()
    assert ran.code == 1
    assert value(ran.out, "poisson-graph").startswith("not installed")
    held = facts(box)["tools"][UP]
    assert (held["state"], held["version"], held["floor"]) == ("missing", None, FLOORS[UP])


UNREADABLE = ["banana", "1.0+local", "1!2.0", "1.x", "v1.0", "1.0-1", "1.0.post1.a1", "1..0"]


@not_on_3_14
@pytest.mark.parametrize("version", UNREADABLE)
@pytest.mark.parametrize("name", TOOLS)
def test_f2_24_a_version_outside_the_form_could_not_be_read(box: Box, name: str, version: str) -> None:
    box.world(**with_tool(name, version))
    check_tool(box, name, "unreadable_version", s5.tool_value("unreadable_version", name), version=version)
    assert version not in tool_line(box.doctor().out, name)


@not_on_3_14
@pytest.mark.parametrize("name", TOOLS)
def test_f2_24_too_old(box: Box, name: str) -> None:
    old = s5.below(FLOORS[name])
    box.world(**with_tool(name, old))
    check_tool(box, name, "too_old", s5.tool_value("too_old", name, found=old, floor=FLOORS[name]), version=old)


@not_on_3_14
@pytest.mark.parametrize("name", TOOLS)
def test_f2_24_no_fit(box: Box, name: str) -> None:
    box.world(needs={name: ["rich>=14.2.0", "mcp==1.0.0", f"{DEMO}==9.9.9"]})
    said = s5.tool_value("no_fit", name, found=installed(name), needs="mcp==1.0.0", other=MCP)
    check_tool(box, name, "no_fit", said, version=installed(name))


NO_START = {
    "it exits 3": (lambda name: Script(code=3), "start"),
    "it exits 1 and prints nothing": (lambda name: Script(says="", code=1), "start"),
    "it prints nothing": (lambda name: Script(says=""), "start"),
    "its script is not there": (lambda name: Script(there=False), "start"),
    "its script cannot be run": (lambda name: Script(mode=0o644), "start"),
    "its interpreter is not there": (lambda name: Script(interpreter="/nowhere/f5/python"), "start"),
    "it prints another name": (lambda name: Script(says=f"poisson-other {installed(name)}"), "start"),
    "it prints its name and no version": (lambda name: Script(says=name), "start"),
    "it prints another version": (lambda name: Script(says=f"{name} 8.8.8 (Python 3.12.7)"), "version"),
}


@not_on_3_14
@pytest.mark.parametrize("why", list(NO_START))
@pytest.mark.parametrize("name", TOOLS)
def test_f2_24_no_start(box: Box, name: str, why: str) -> None:
    make, tail = NO_START[why]
    box.world(scripts={name: make(name)})
    said = s5.tool_value("no_start", name, found=installed(name), why=tail, said="8.8.8")
    check_tool(box, name, "no_start", said, version=installed(name))


@not_on_3_14
@pytest.mark.parametrize("name", TOOLS[:4])
def test_f2_24_the_version_command_may_say_more_after_its_first_two_words(box: Box, name: str) -> None:
    # As the four tools print today: `poisson-trace 0.1.0 (poisson-prove 0.5.2, Python 3.12.7)`.
    box.world(scripts={name: Script(says=f"{name} {VERSIONS[name]} (poisson-prove 0.5.2, Python 3.12.7)")})
    check_tool(box, name, "ok", VERSIONS[name], version=VERSIONS[name])


BROKEN = Script(code=3)
FIRST_WINS = {
    "missing, and its script still there": ("missing", {"tools": {PROVE: None}}, None),
    "unreadable and not starting": ("unreadable_version", {"tools": {PROVE: "banana"}, "scripts": {PROVE: BROKEN}}, "banana"),
    "unreadable and not fitting": ("unreadable_version", {"tools": {PROVE: "banana"}, "needs": {PROVE: ["mcp==1.0.0"]}}, "banana"),
    "too old and not starting": ("too_old", {"tools": {PROVE: "0.0.0.1"}, "scripts": {PROVE: BROKEN}}, "0.0.0.1"),
    "too old and not fitting": ("too_old", {"tools": {PROVE: "0.0.0.1"}, "needs": {PROVE: ["mcp==1.0.0"]}}, "0.0.0.1"),
    "too old, not fitting and not starting": (
        "too_old", {"tools": {PROVE: "0.0.0.1"}, "needs": {PROVE: ["mcp==1.0.0"]}, "scripts": {PROVE: BROKEN}}, "0.0.0.1"),
    "not fitting and not starting": ("no_fit", {"needs": {PROVE: ["mcp==1.0.0"]}, "scripts": {PROVE: BROKEN}}, VERSIONS[PROVE]),
    "not starting and newer than tested": ("no_start", {"scripts": {PROVE: BROKEN}, "tested": {PROVE: "0.5.1"}}, VERSIONS[PROVE]),
    "not fitting and newer than tested": ("no_fit", {"needs": {PROVE: ["mcp==1.0.0"]}, "tested": {PROVE: "0.5.1"}}, VERSIONS[PROVE]),
}  # fmt: skip


@not_on_3_14
@pytest.mark.parametrize("which", list(FIRST_WINS))
def test_f2_24_the_first_state_that_applies_wins(box: Box, which: str) -> None:
    state, given, version = FIRST_WINS[which]
    box.world(**given)
    held = facts(box)["tools"][PROVE]
    assert (held["state"], held["version"]) == (state, version)
    line = value(box.doctor().out, PROVE)
    if state == "too_old":
        assert line == s5.tool_value("too_old", PROVE, found="0.0.0.1", floor=FLOORS[PROVE])
        assert "not installed" not in line and "did not start" not in line
    if state == "missing":
        assert line == s5.tool_value("missing", PROVE, floor=FLOORS[PROVE])


# Tasks' ninth state: installed and starting, with its tokenizer file not among its installed files.


@not_on_3_14
def test_f2_24_tasks_with_no_tokenizer_file_is_not_set_up(box: Box) -> None:
    box.world(tokenizer=False)
    said = s5.tool_value(s5.NOT_SET_UP, TASKS, found=VERSIONS[TASKS])
    assert said == f"{VERSIONS[TASKS]} · its tokenizer is not fetched yet. only poisson tasks needs it: the demo, the dashboard and your coding agent's tools run without it. run: poisson tasks doctor --fix --yes"
    ran = box.doctor()
    assert value(ran.out, TASKS) == said and ran.code == 0, ran.said
    held = facts(box)["tools"][TASKS]
    assert held == s5.tool_entry(VERSIONS[TASKS], FLOORS[TASKS], VERSIONS[TASKS], s5.NOT_SET_UP,
                                 next="poisson tasks doctor --fix --yes")  # fmt: skip
    assert s5.TASKS_STATES.index(s5.NOT_SET_UP) == s5.TASKS_STATES.index("no_start") + 1
    assert s5.TASKS_STATES.index(s5.NOT_SET_UP) + 1 == s5.TASKS_STATES.index("newer_than_tested")


@not_on_3_14
def test_f2_24_the_spec_s_own_not_set_up_line(box: Box) -> None:
    box.world(tools={TASKS: "0.4.4"}, floors={TASKS: "0.4.4"}, tokenizer=False)
    line = [one for one in box.doctor().out.splitlines() if one.startswith("poisson-tasks")]
    assert line == ["poisson-tasks     0.4.4 · its tokenizer is not fetched yet. only poisson tasks needs it: the demo, the dashboard and your coding agent's tools run without it. run: poisson tasks doctor --fix --yes"]


@not_on_3_14
def test_f2_24_only_tasks_is_ever_not_set_up(box: Box) -> None:
    box.world(tokenizer=False)
    told = facts(box)["tools"]
    assert {name: told[name]["state"] for name in TOOLS} == {**{name: "ok" for name in TOOLS}, TASKS: s5.NOT_SET_UP}
    assert {name: told[name]["ready"] for name in TOOLS} == {**{name: True for name in TOOLS}, TASKS: False}


@not_on_3_14
@pytest.mark.parametrize("how", ["unreadable", True])
def test_f2_24_the_tokenizer_file_is_only_looked_for(box: Box, how: Any) -> None:
    """A file that is there is enough: it is not opened, hashed or fetched, and Tasks is not imported."""
    box.world(tokenizer=how)
    for flags in ((), ("--json",)):
        ran = box.doctor(*flags, env={"F2_NO_NETWORK": "1"})
        assert ran.code == 0, ran.said
        log = box.audit_file.read_text(encoding="utf-8")
        assert [line for line in log.splitlines() if '"open"' in line and s5.TOKENIZER[-1] in line] == [], "the tokenizer was opened"
        assert box.audit("network") == []
        assert [name for name in box.modules() if s5.tool_package(name)] == []
    assert facts(box)["tools"][TASKS]["state"] == "ok"


@not_on_3_14
def test_f2_24_a_tokenizer_file_outside_its_own_folder_does_not_count(box: Box) -> None:
    box.world(tokenizer="elsewhere")
    assert facts(box)["tools"][TASKS]["state"] == s5.NOT_SET_UP


NOT_SET_UP_ORDER = {
    "not installed": ({"tools": {TASKS: None}}, "missing"),
    "a version that cannot be read": ({"tools": {TASKS: "banana"}}, "unreadable_version"),
    "too old": ({"tools": {TASKS: "0.0.0.1"}}, "too_old"),
    "not fitting": ({"needs": {TASKS: ["mcp==1.0.0"]}}, "no_fit"),
    "not starting": ({"scripts": {TASKS: Script(code=3)}}, "no_start"),
    "newer than tested": ({"tested": {TASKS: FLOORS[TASKS]}}, s5.NOT_SET_UP),
    "at the tested version": ({}, s5.NOT_SET_UP),
}


@not_on_3_14
@pytest.mark.parametrize("which", list(NOT_SET_UP_ORDER))
def test_f2_24_not_set_up_is_tried_after_no_start_and_before_newer_than_tested(box: Box, which: str) -> None:
    given, state = NOT_SET_UP_ORDER[which]
    box.world(tokenizer=False, **given)
    assert facts(box)["tools"][TASKS]["state"] == state
    box.world(**given)
    with_it = facts(box)["tools"][TASKS]["state"]
    assert with_it == (state if state != s5.NOT_SET_UP else ("newer_than_tested" if "tested" in given else "ok"))


@not_on_3_14
def test_f2_24_each_tool_has_its_own_state(box: Box) -> None:
    box.world(upstream=UPSTREAM, tools={PROVE: None, TRACE: "0.0.0.1"}, needs={TASKS: ["mcp<2"]},
              scripts={BREAK: Script(code=9)}, tested={UP: "0.1.0"})  # fmt: skip
    told = facts(box)["tools"]
    assert {name: told[name]["state"] for name in TOOLS} == {
        PROVE: "missing", TRACE: "too_old", TASKS: "no_fit", BREAK: "no_start", UP: "newer_than_tested"}  # fmt: skip


@not_on_3_14
def test_f2_24_a_marked_tool_on_3_11_to_3_13_is_never_wrong_python(box: Box) -> None:
    assert {facts(box)["tools"][name]["state"] for name in s5.TWO_MARKED} == {"ok"}
    box.world(tools={TRACE: None, TASKS: None}, markers=s5.TWO_MARKED)
    for name in s5.TWO_MARKED:
        assert facts(box)["tools"][name]["state"] == "missing"
        assert "Python" not in value(box.doctor().out, name)


# --- F2.25 ----------------------------------------------------------------------------------------


def check_demo(box: Box, state: str, said: str, *, version: str | None, system: str | None = None) -> None:
    ran = box.doctor()
    assert value(ran.out, "the demo") == said, ran.out
    assert ran.code == (0 if state == "ok" else 1), ran.said
    held = facts(box)["demo"]
    assert list(held) == s5.DEMO_KEYS
    assert held == {"version": version, "needs": s5.DEMO_VERSION, "state": state, "system": system}


@not_on_3_14
def test_f2_25_ok(box: Box) -> None:
    check_demo(box, "ok", s5.demo_value("ok", found=s5.DEMO_VERSION), version=s5.DEMO_VERSION, system=s5.DEMO_SYSTEM)


@not_on_3_14
def test_f2_25_missing(box: Box) -> None:
    box.world(demo=None)
    check_demo(box, "missing", s5.demo_value("missing"), version=None)


@not_on_3_14
@pytest.mark.parametrize("found", ["0.2.0", "0.1.6", "0.1.7.post1", "0.1.7a1"])
def test_f2_25_wrong_version(box: Box, found: str) -> None:
    box.world(demo=Demo(version=found))
    check_demo(box, "wrong_version", s5.demo_value("wrong_version", found=found), version=found)


@not_on_3_14
@pytest.mark.parametrize("manifest", ["none", "not json", "another schema", "a list"])
def test_f2_25_unreadable(box: Box, manifest: str) -> None:
    box.world(demo=Demo(manifest=manifest))
    check_demo(box, "unreadable", s5.demo_value("unreadable", found=s5.DEMO_VERSION), version=s5.DEMO_VERSION)
    assert MARK not in box.doctor().said


@not_on_3_14
@pytest.mark.parametrize("missing", [1, 3, 12])
def test_f2_25_incomplete(box: Box, missing: int) -> None:
    box.world(demo=Demo(missing=missing))
    said = s5.demo_value("incomplete", found=s5.DEMO_VERSION, missing=missing)
    check_demo(box, "incomplete", said, version=s5.DEMO_VERSION, system=s5.DEMO_SYSTEM)


@not_on_3_14
def test_f2_25_the_count_is_of_the_tapes_the_manifest_names(box: Box) -> None:
    box.world(demo=Demo(missing=3, a_side=168))
    assert value(box.doctor().out, "the demo") == f"{s5.DEMO_VERSION} · 3 of 336 recorded replies are missing"


@not_on_3_14
def test_f2_25_a_tape_is_looked_for_under_its_sides_folder_by_its_bare_name(box: Box) -> None:
    """The manifest names a tape by its file name alone, the same name on both sides, and the
    file is `tapes/<side>/<name>`. One side's tape gone is missing though the other side holds
    the same name, and a tape lying beside the manifest is not where it belongs."""
    box.world()
    manifest = json.loads((s5.demo_folder(box) / "demo.json").read_text(encoding="utf-8"))
    names = [tape["file"] for tape in manifest["sides"]["base"]["tapes"]]
    assert names and all("/" not in name for name in names)
    assert [tape["file"] for tape in manifest["sides"]["change"]["tapes"]] == names
    assert set(manifest["sides"]["base"]["tree"]) == {"commit"}
    assert set(manifest["sides"]["change"]["tree"]) == {"commit", "patch_sha256"}
    check_demo(box, "ok", s5.demo_value("ok", found=s5.DEMO_VERSION), version=s5.DEMO_VERSION, system=s5.DEMO_SYSTEM)
    (s5.demo_folder(box) / "tapes" / "change" / names[0]).unlink()
    assert (s5.demo_folder(box) / "tapes" / "base" / names[0]).is_file()
    said = s5.demo_value("incomplete", found=s5.DEMO_VERSION, missing=1)
    check_demo(box, "incomplete", said, version=s5.DEMO_VERSION, system=s5.DEMO_SYSTEM)
    box.world(demo=Demo(misplaced=2))
    said = s5.demo_value("incomplete", found=s5.DEMO_VERSION, missing=2)
    check_demo(box, "incomplete", said, version=s5.DEMO_VERSION, system=s5.DEMO_SYSTEM)


NOT_PLAIN = ["Airline Agents", "../../etc", "air\x1b[31mline", "", " ", "a" * 200, 7, None, ["airline"], "naïve", "a/b"]


@not_on_3_14
@pytest.mark.parametrize("system", NOT_PLAIN, ids=[repr(one)[:20] for one in NOT_PLAIN])
def test_f2_25_a_system_name_that_is_not_plain_is_not_printed(box: Box, system: Any) -> None:
    box.world(demo=Demo(system=system))
    check_demo(box, "ok", s5.demo_value("ok", found=s5.DEMO_VERSION, system=None), version=s5.DEMO_VERSION)
    if isinstance(system, str) and system.strip():
        assert system not in box.doctor().said


@not_on_3_14
@pytest.mark.parametrize("system", ["airline-agents", "cs-agents", "a", "demo2"])
def test_f2_25_a_plain_system_name_is_printed(box: Box, system: str) -> None:
    box.world(demo=Demo(system=system))
    check_demo(box, "ok", s5.demo_value("ok", found=s5.DEMO_VERSION, system=system), version=s5.DEMO_VERSION, system=system)


@not_on_3_14
def test_f2_25_no_tape_is_opened(box: Box) -> None:
    box.world(demo=Demo(unreadable_tapes=True))
    check_demo(box, "ok", s5.demo_value("ok", found=s5.DEMO_VERSION), version=s5.DEMO_VERSION, system=s5.DEMO_SYSTEM)
    box.world()
    for flags in ((), ("--json",)):
        box.doctor(*flags)
        tapes = str(s5.demo_folder(box) / "tapes")
        log = (box.audit_file).read_text(encoding="utf-8")
        opened = [line for line in log.splitlines() if '"open"' in line and tapes in line]
        assert opened == [], "a tape was opened"


# --- F2.26 ----------------------------------------------------------------------------------------

HEALTH: dict[str, tuple[dict[str, Any], bool]] = {
    "everything healthy": ({}, False),
    "every tool newer than tested": ({"tested": {name: "0.1.0" for name in TOOLS}}, False),
    "one tool newer than tested": ({"tested": {PROVE: "0.5.1"}}, False),
    "an entry that could not be checked": ({"needs": {BREAK: ["poisson-prove[agent]>=0.1"]}}, False),
    "tasks' tokenizer not fetched": ({"tokenizer": False}, False),
    "tasks' tokenizer not fetched, and tasks newer than tested": ({"tokenizer": False, "tested": {TASKS: "0.1.0"}}, False),
    "prove missing": ({"tools": {PROVE: None}}, True),
    "trace too old": ({"tools": {TRACE: "0.0.0.1"}}, True),
    "tasks with a version that could not be read": ({"tools": {TASKS: "banana"}}, True),
    "break not fitting": ({"needs": {BREAK: ["poisson-prove==0.1.3"]}}, True),
    "prove not starting": ({"scripts": {PROVE: Script(code=3)}}, True),
    "graph too old": ({"upstream": "0.0.9"}, True),
    "graph not starting": ({"scripts": {UP: Script(code=2, says="poisson-graph: the subcommands are deploy and downstream")}}, True),
    "the demo missing": ({"demo": None}, True),
    "the demo at another version": ({"demo": Demo(version="0.2.0")}, True),
    "the demo's manifest unreadable": ({"demo": Demo(manifest="not json")}, True),
    "the demo incomplete": ({"demo": Demo(missing=1)}, True),
    "the lab's requirements unreadable": ({"requires": ["poisson-prove~=0.5", "mcp>=2.3,<3"]}, True),
    "the lab with no metadata": ({"lab": False}, True),
    "stage 1: no poisson-graph": ({"upstream": None}, True),
    "stage 1: no downstream package": ({"downstream": False}, True),
    "stage 1: no mcp sdk": ({"mcp": None}, True),
    "stage 1: mcp sdk 3.0.0": ({"mcp": "3.0.0"}, True),
}  # fmt: skip


@not_on_3_14
@pytest.mark.parametrize("json_flag", [(), ("--json",)], ids=["the screen", "--json"])
@pytest.mark.parametrize("scene", ["an empty folder", "installed"])
@pytest.mark.parametrize("health", list(HEALTH))
def test_f2_26_doctor_exits_1_exactly_when_something_failed(box: Box, health: str, scene: str, json_flag: tuple[str, ...]) -> None:
    given, fails = HEALTH[health]
    box.world(**given)
    SCENES[scene][0](box)
    ran = box.doctor(*json_flag)
    assert ran.code == (1 if fails else 0), ran.said
    assert "Traceback" not in ran.err


@not_on_3_14
@pytest.mark.parametrize("health", list(HEALTH))
def test_f2_26_ready_needs_that_nothing_failed(box: Box, health: str) -> None:
    given, fails = HEALTH[health]
    box.world(**given)
    SCENES["installed"][0](box)
    screen = box.doctor()
    doc = facts(box)
    assert doc["ready"] is ends_ready(screen.out) is (not fails)


@not_on_3_14
def test_f2_26_newer_than_tested_alone_exits_0_and_keeps_ready(box: Box) -> None:
    box.world(tested={name: "0.1.0" for name in TOOLS})
    SCENES["installed"][0](box)
    ran = box.doctor()
    assert ran.code == 0 and ran.out.splitlines()[-1] == READY
    assert "run:" not in ran.out, "newer than tested prints no command"
    assert facts(box)["ready"] is True


@not_on_3_14
def test_f2_26_not_set_up_alone_exits_0_and_keeps_ready(box: Box) -> None:
    box.world(tokenizer=False)
    SCENES["installed"][0](box)
    ran = box.doctor()
    assert ran.code == 0 and ran.out.splitlines()[-1] == READY, ran.said
    assert [line for line in ran.out.splitlines() if "run:" in line] == [
        f"{'poisson-tasks':<18}" + s5.tool_value(s5.NOT_SET_UP, TASKS, found=VERSIONS[TASKS])]  # fmt: skip
    doc, _ = one_document(box.doctor("--json").out)
    assert box.doctor("--json").code == 0
    assert doc["ready"] is True
    assert (doc["tools"][TASKS]["state"], doc["tools"][TASKS]["ready"], doc["tools"][TASKS]["next"]) == (
        s5.NOT_SET_UP, False, s5.TASKS_SET_UP)  # fmt: skip


@not_on_3_14
def test_f2_26_not_set_up_in_an_empty_folder_leaves_the_folders_own_step(box: Box) -> None:
    """On a clean install in a new folder: the Tasks line carries its command, the last line is
    still the step for a folder with no setup file, and the exit is 0."""
    SCENES["an empty folder"][0](box)
    with_it = box.doctor()
    box.world(tokenizer=False)
    SCENES["an empty folder"][0](box)
    ran = box.doctor()
    assert ran.code == with_it.code == 0, ran.said
    assert last_line(ran.out) == last_line(with_it.out) and last_line(ran.out).startswith(NOT_READY)
    assert "poisson tasks doctor" not in last_line(ran.out) and "poisson-tasks doctor" not in last_line(ran.out)
    assert value(ran.out, TASKS) == s5.tool_value(s5.NOT_SET_UP, TASKS, found=VERSIONS[TASKS])
    assert [a for a, b in zip(ran.out.splitlines(), with_it.out.splitlines(), strict=True) if a != b] == [
        f"{'poisson-tasks':<18}" + s5.tool_value(s5.NOT_SET_UP, TASKS, found=VERSIONS[TASKS])]  # fmt: skip


# --- F2.27 ----------------------------------------------------------------------------------------


def the_step(box: Box) -> str:
    last = last_line(box.doctor().out)
    assert last.startswith(NOT_READY + "  "), last
    return last[len(NOT_READY) + 2 :]


STEPS: dict[str, tuple[Any, Any]] = {
    "missing": (lambda n: with_tool(n, None), lambda n: s5.step("missing", name=n, floor=FLOORS[n])),
    "unreadable_version": (lambda n: with_tool(n, "banana"), lambda n: s5.step("unreadable_version", name=n, floor=FLOORS[n])),
    "too_old": (lambda n: with_tool(n, "0.0.0.1"), lambda n: s5.step("too_old", name=n, floor=FLOORS[n])),
    "no_fit": (lambda n: {"needs": {n: ["mcp==1.0.0"]}},
               lambda n: s5.step("no_fit", name=n, found=installed(n), other="mcp", other_found=MCP)),
    "no_start": (lambda n: {"scripts": {n: Script(code=3)}}, lambda n: s5.step("no_start", name=n, found=installed(n))),
}  # fmt: skip


@not_on_3_14
@pytest.mark.parametrize("kind", list(STEPS))
@pytest.mark.parametrize("name", TOOLS)
def test_f2_27_a_tools_step_is_section_3_3s_to_the_character(box: Box, name: str, kind: str) -> None:
    if (name, kind) == (UP, "missing"):
        box.world(upstream=None)
        assert the_step(box) == s5.step("upstream")
        return
    given, wanted = STEPS[kind]
    box.world(**given(name))
    SCENES["installed"][0](box)
    assert the_step(box) == wanted(name)


@not_on_3_14
@pytest.mark.parametrize("kind", list(STEPS))
@pytest.mark.parametrize("name", TOOLS)
def test_f2_27_a_tools_entry_holds_the_command_of_its_step(box: Box, name: str, kind: str) -> None:
    given, wanted = STEPS[kind]
    box.world(**given(name))
    SCENES["installed"][0](box)
    held = facts(box)["tools"][name]
    assert (held["state"], held["ready"]) == (kind, False)
    assert held["next"] == wanted(name).split(" run: ", 1)[1]
    assert facts(box)["ready"] is False


@not_on_3_14
def test_f2_27_each_failing_tool_holds_its_own_command_and_a_ready_one_holds_none(box: Box) -> None:
    box.world(tools={PROVE: None, TRACE: "0.0.0.1"}, scripts={BREAK: Script(code=9)}, tokenizer=False)
    told = facts(box)["tools"]
    assert {name: told[name]["next"] for name in TOOLS} == {
        PROVE: s5.tool_next("missing", name=PROVE, floor=FLOORS[PROVE]),
        TRACE: s5.tool_next("too_old", name=TRACE, floor=FLOORS[TRACE]),
        TASKS: s5.TASKS_SET_UP,
        BREAK: s5.tool_next("no_start", name=BREAK, found=VERSIONS[BREAK]),
        UP: None,
    }
    assert the_step(box) == s5.step("missing", name=PROVE, floor=FLOORS[PROVE])


@not_on_3_14
def test_f2_27_not_set_up_is_never_the_not_ready_step(box: Box) -> None:
    box.world(tokenizer=False, tools={BREAK: None})
    SCENES["installed"][0](box)
    assert the_step(box) == s5.step("missing", name=BREAK, floor=FLOORS[BREAK])
    box.world(tokenizer=False, demo=None)
    SCENES["installed"][0](box)
    assert the_step(box) == s5.step("demo_missing")
    ran = box.doctor()
    assert ran.out.count("run:") == 2 and ran.code == 1


@not_on_3_14
def test_f2_27_the_spec_s_own_examples(box: Box) -> None:
    """The worked examples of a tool's value and step: Break 0.1.0's own pins beside Prove 0.5.2."""
    box.world(tools={PROVE: "0.5.2", BREAK: "0.1.0", TRACE: "0.1.0"}, floors={PROVE: "0.5.0", BREAK: "0.1.0", TRACE: "0.1.0"},
              needs={BREAK: ["poisson-prove==0.1.3", "poisson-trace==0.1.0a1", "prompt-toolkit>=3.0.53",
                             "questionary>=2.1.1", "rich>=14.2.0", 'pytest>=9.1.1; extra == "dev"']})  # fmt: skip
    ran = box.doctor()
    assert value(ran.out, BREAK) == "0.1.0 · it needs poisson-prove==0.1.3, and 0.5.2 is installed"
    assert last_line(ran.out) == ("not ready  poisson-break 0.1.0 does not fit beside poisson-prove 0.5.2. "
                                  f"run: pip install --upgrade{PRE} poisson-labs")  # fmt: skip
    box.world(tools={PROVE: "0.4.0"}, floors={PROVE: "0.5.0"})
    ran = box.doctor()
    assert value(ran.out, PROVE) == "0.4.0 · poisson-labs needs 0.5.0 or later"
    assert last_line(ran.out) == 'not ready  poisson-prove 0.5.0 or later is needed. run: pip install --upgrade "poisson-prove>=0.5.0"'
    box.world(tools={PROVE: None}, floors={PROVE: "0.5.0"})
    ran = box.doctor()
    assert value(ran.out, PROVE) == "not installed · poisson-labs needs 0.5.0 or later"
    assert last_line(ran.out) == 'not ready  poisson-prove is needed. run: pip install "poisson-prove>=0.5.0"'
    box.world(tools={PROVE: "0.5.2"}, scripts={PROVE: Script(code=3)})
    assert last_line(box.doctor().out) == 'not ready  poisson-prove 0.5.2 does not start. run: pip install --force-reinstall "poisson-prove==0.5.2"'
    box.world(tools={PROVE: "1.x"}, floors={PROVE: "0.5.0"})
    assert last_line(box.doctor().out) == ("not ready  poisson-prove's version could not be read. "
                                           'run: pip install --force-reinstall "poisson-prove>=0.5.0"')  # fmt: skip
    box.world(tools={PROVE: "0.6.0"}, tested={PROVE: "0.5.2"})
    assert value(box.doctor().out, PROVE) == "0.6.0 · newer than this poisson-labs was tested with (0.5.2)"


@not_on_3_14
def test_f2_27_no_fit_on_a_package_that_is_not_installed(box: Box) -> None:
    # A requirement on a package that is not installed is a no-fit too.
    box.world(tools={BREAK: "0.1.0"}, floors={BREAK: "0.1.0"}, needs={BREAK: [f"{DEMO}==0.1.7"]}, demo=None)
    ran = box.doctor()
    assert value(ran.out, BREAK) == f"0.1.0 · it needs {DEMO}==0.1.7, and {DEMO} is not installed"
    assert last_line(ran.out) == f"not ready  poisson-break 0.1.0 does not fit without {DEMO}. run: pip install --upgrade{PRE} poisson-labs"


DEMO_STEPS = {
    "missing": (None, "demo_missing"),
    "wrong_version": (Demo(version="0.2.0"), "demo_wrong_version"),
    "unreadable": (Demo(manifest="none"), "demo_unreadable"),
    "incomplete": (Demo(missing=2), "demo_incomplete"),
}


@not_on_3_14
@pytest.mark.parametrize("state", list(DEMO_STEPS))
def test_f2_27_the_demos_step_is_section_3_4s(box: Box, state: str) -> None:
    demo, kind = DEMO_STEPS[state]
    box.world(demo=demo)
    SCENES["installed"][0](box)
    assert the_step(box) == s5.step(kind)
    assert facts(box)["demo"]["state"] == state


@not_on_3_14
def test_f2_27_the_labs_own_step_and_line(box: Box) -> None:
    box.world(requires=["poisson-graph>=0.1.0", "mcp>=2.3,<3", "poisson-prove~=0.5"])
    SCENES["installed"][0](box)
    ran = box.doctor()
    assert value(ran.out, "poisson labs") == f"{lab_version()} · {s5.LAB_UNREADABLE}"
    assert the_step(box) == s5.step("lab")
    assert the_step(box) == f"poisson-labs could not be read. run: pip install --force-reinstall{PRE} poisson-labs"


BEFORE = {
    "stage 1's Graph step before the SDK's": ({"upstream": None, "mcp": None}, lambda: s5.step("upstream")),
    "stage 1's Graph step before a tool's": ({"downstream": False, "tools": {PROVE: None}}, lambda: s5.step("upstream")),
    "the SDK's before the lab's own": ({"mcp": None, "requires": [one.replace("poisson-prove>=", "poisson-prove~=") for one in s5.lab_requires()]},
                                       lambda: s5.step("sdk")),
    "the SDK's before a tool's": ({"mcp": "3.0.0", "tools": {PROVE: None}}, lambda: s5.step("sdk")),
    "the lab's own before the demo's": ({"requires": ["poisson-prove"], "demo": None}, lambda: s5.step("lab")),
    "Prove's before Trace's": ({"tools": {PROVE: "0.0.0.1", TRACE: None}}, lambda: s5.step("too_old", name=PROVE, floor=FLOORS[PROVE])),
    "Trace's before Tasks's": ({"tools": {TRACE: None, TASKS: None}}, lambda: s5.step("missing", name=TRACE, floor=FLOORS[TRACE])),
    "Tasks's before Break's": ({"tools": {TASKS: None, BREAK: None}}, lambda: s5.step("missing", name=TASKS, floor=FLOORS[TASKS])),
    "Break's before Graph's stage 5 states": ({"upstream": "0.0.9", "tools": {BREAK: None}},
                                                 lambda: s5.step("missing", name=BREAK, floor=FLOORS[BREAK])),
    "Graph's stage 5 states before the demo's": ({"upstream": "0.0.9", "demo": None},
                                                    lambda: s5.step("too_old", name=UP, floor=FLOORS[UP])),
    "a tool's before the demo's": ({"scripts": {BREAK: Script(code=3)}, "demo": None},
                                   lambda: s5.step("no_start", name=BREAK, found=VERSIONS[BREAK])),
}  # fmt: skip


@not_on_3_14
@pytest.mark.parametrize("which", list(BEFORE))
def test_f2_27_the_step_is_the_first_failure_in_section_4_1s_order(box: Box, which: str) -> None:
    given, wanted = BEFORE[which]
    box.world(**given)
    SCENES["installed"][0](box)
    assert the_step(box) == wanted()


@not_on_3_14
@pytest.mark.parametrize("scene", ["an empty folder", "a setup file that is not TOML"])
def test_f2_27_a_tool_or_the_demo_comes_before_the_folder(box: Box, scene: str) -> None:
    SCENES[scene][0](box)
    folder_step = the_step(box)
    box.world(demo=None)
    SCENES[scene][0](box)
    assert the_step(box) == s5.step("demo_missing") != folder_step
    box.world(tools={BREAK: None})
    SCENES[scene][0](box)
    assert the_step(box) == s5.step("missing", name=BREAK, floor=FLOORS[BREAK])


@not_on_3_14
def test_f2_27_the_screen_ends_in_exactly_one_step(box: Box) -> None:
    box.world(tools={PROVE: None, TRACE: None}, demo=None)
    ran = box.doctor()
    assert sum(line.startswith(NOT_READY) for line in ran.out.splitlines()) == 1
    assert ran.out.count("run:") == 1


# --- F2.28 ----------------------------------------------------------------------------------------

#: A world for each step that names a command, with the step it gives.
COMMANDS: dict[str, tuple[dict[str, Any], Any]] = {
    "missing": ({"tools": {PROVE: None}}, lambda f, p: s5.step("missing", f, pre=p, name=PROVE, floor=FLOORS[PROVE])),
    "unreadable_version": ({"tools": {PROVE: "banana"}}, lambda f, p: s5.step("unreadable_version", f, pre=p, name=PROVE, floor=FLOORS[PROVE])),
    "too_old": ({"tools": {PROVE: "0.0.0.1"}}, lambda f, p: s5.step("too_old", f, pre=p, name=PROVE, floor=FLOORS[PROVE])),
    "no_fit": ({"needs": {PROVE: ["mcp==1.0.0"]}}, lambda f, p: s5.step("no_fit", f, pre=p, name=PROVE, found=VERSIONS[PROVE], other="mcp", other_found=MCP)),
    "no_start": ({"scripts": {PROVE: Script(code=3)}}, lambda f, p: s5.step("no_start", f, pre=p, name=PROVE, found=VERSIONS[PROVE])),
    "the demo missing": ({"demo": None}, lambda f, p: s5.step("demo_missing", f, pre=p)),
    "the demo at another version": ({"demo": Demo(version="0.2.0")}, lambda f, p: s5.step("demo_wrong_version", f, pre=p)),
    "the demo unreadable": ({"demo": Demo(manifest="none")}, lambda f, p: s5.step("demo_unreadable", f, pre=p)),
    "the demo incomplete": ({"demo": Demo(missing=1)}, lambda f, p: s5.step("demo_incomplete", f, pre=p)),
    "the lab's requirements": ({"requires": ["poisson-prove"]}, lambda f, p: s5.step("lab", f, pre=p)),
    "stage 1: Graph": ({"upstream": None}, lambda f, p: s5.step("upstream", f, pre=p)),
    "stage 1: the SDK": ({"mcp": None}, lambda f, p: s5.step("sdk", f, pre=p)),
}  # fmt: skip


def made_by(box: Box, how: str, **given: Any) -> str:
    """Make the environment the way one installer leaves it, and return the installer's form."""
    installer, receipt, form = s5.MADE_BY[how]
    s5.fresh_env(box, receipt=receipt)
    box.world(installer=installer, **given)
    return form


@not_on_3_14
@pytest.mark.parametrize("how", list(s5.MADE_BY))
@pytest.mark.parametrize("which", list(COMMANDS))
def test_f2_28_every_command_is_in_the_installers_form(box: Box, which: str, how: str) -> None:
    given, wanted = COMMANDS[which]
    form = made_by(box, how, **given)
    SCENES["installed"][0](box)
    assert the_step(box) == wanted(form, s5.LAB_PRE)
    doc = facts(box)
    assert doc["installer"] == s5.JSON_INSTALLER[how]
    if which in s5.STATES:  # a tool's own entry holds the same command, in the same form
        assert doc["tools"][PROVE]["next"] == wanted(form, s5.LAB_PRE).split(" run: ", 1)[1]


@not_on_3_14
@pytest.mark.parametrize("receipt", [False, True], ids=["as this Python was installed", "as a uv tool"])
def test_f2_28_stage_1s_newer_record_line_is_in_the_installers_form(box: Box, receipt: bool) -> None:
    """The older line for a record written by a newer version, reached as `test_f2b_7`'s test
    reaches it: through F7 as built, so nothing is made up and the five tools are the ones this
    Python really has."""
    s5.fresh_env(box, receipt=receipt)
    box.setup()
    box.register()
    box.record_file.write_text('{"schema": "poisson.lab.registration/2", "here": "cs-agents"}', encoding="utf-8")
    box.as_built()
    ran = box.doctor()
    assert value(ran.out, "this checkout") == "the record was written by a newer poisson-labs"
    form = "uv tool" if receipt else s5.real_form()
    assert last_line(ran.out) == f"{NOT_READY}  " + s5.step("newer", form), ran.out


@not_on_3_14
@pytest.mark.parametrize("how", ["INSTALLER says pip", "INSTALLER says uv", "uv's tool receipt"])
@pytest.mark.parametrize("which", list(COMMANDS))
def test_f2_28_pre_is_printed_exactly_when_the_lab_is_installed_and_is_a_pre_release(box: Box, which: str, how: str) -> None:
    given, wanted = COMMANDS[which]
    form = made_by(box, how, **given)
    for version, pre in (("0.6.0a1", True), ("1.0.0rc2", True), ("0.7.0b3", True), ("0.6.0.dev4", True),
                         ("0.6.0", False), ("1.0.0.post1", False)):  # fmt: skip
        ran = box.doctor(env={"F2_LAB_VERSION": version})
        last = last_line(ran.out)
        assert last == f"{NOT_READY}  {wanted(form, pre)}", version
        command = last.split("run: ", 1)[1]
        asks_pre = "--pre" in command.split() or "--prerelease" in command.split()
        installs_the_lab = command.split()[-1] == "poisson-labs"
        assert asks_pre is (pre and installs_the_lab), command


@not_on_3_14
def test_f2_28_a_command_that_installs_a_tool_never_carries_pre(box: Box) -> None:
    for which in ("missing", "unreadable_version", "too_old", "no_start", "the demo missing", "stage 1: the SDK"):
        box.world(**COMMANDS[which][0])
        command = the_step(box).split("run: ", 1)[1]
        assert "--pre" not in command and "--prerelease" not in command, command


@not_on_3_14
@pytest.mark.parametrize("how", list(s5.MADE_BY))
def test_f2_28_a_command_names_no_path_of_this_machine(box: Box, how: str) -> None:
    made_by(box, how, tools={PROVE: None})
    ran = box.doctor()
    assert str(box.root) not in ran.said and str(box.env.top) not in ran.said


# --- F2.29 ----------------------------------------------------------------------------------------


@not_on_3_14
@pytest.mark.parametrize("floor", ["0.8.8", "3.1.4", "0.5.0", "12.0.0.post2"])
def test_f2_29_the_floor_printed_is_the_one_in_the_labs_metadata(box: Box, floor: str) -> None:
    box.world(tools={PROVE: None}, floors={PROVE: floor}, tested={PROVE: "77.7.7"})
    ran = box.doctor()
    assert value(ran.out, PROVE) == s5.tool_value("missing", PROVE, floor=floor)
    assert "77.7.7" not in ran.out
    assert the_step(box) == s5.step("missing", name=PROVE, floor=floor)
    box.world(tools={PROVE: "0.0.0.1"}, floors={PROVE: floor})
    assert value(box.doctor().out, PROVE) == s5.tool_value("too_old", PROVE, found="0.0.0.1", floor=floor)
    assert the_step(box) == s5.step("too_old", name=PROVE, floor=floor)
    assert facts(box)["tools"][PROVE]["floor"] == floor


@not_on_3_14
def test_f2_29_the_demos_version_is_the_one_in_the_labs_metadata(box: Box) -> None:
    box.world(demo=None, demo_needs="4.2.1")
    ran = box.doctor()
    assert value(ran.out, "the demo") == s5.demo_value("missing", needs="4.2.1")
    assert the_step(box) == s5.step("demo_missing", needs="4.2.1")
    box.world(demo=Demo(version="0.1.7"), demo_needs="4.2.1")
    assert value(box.doctor().out, "the demo") == s5.demo_value("wrong_version", found="0.1.7", needs="4.2.1")
    assert facts(box)["demo"]["needs"] == "4.2.1"


@not_on_3_14
def test_f2_29_a_floor_moved_in_the_metadata_moves_the_state(box: Box) -> None:
    assert facts(box)["tools"][PROVE]["state"] == "ok"
    box.world(floors={PROVE: s5.above(VERSIONS[PROVE])})
    assert facts(box)["tools"][PROVE]["state"] == "too_old"


def _with(line: str, name: str = PROVE) -> list[str]:
    """The lab's lines with the plain requirement on `name` written another way. A line an extra
    brings is left as it is."""
    def names(one: str) -> bool:
        return "extra ==" not in one and one.split(">")[0].split("=")[0].split(";")[0].strip() == name

    assert sum(names(one) for one in s5.lab_requires()) == 1, name
    return [line if names(one) else one for one in s5.lab_requires()]


NOT_READ = {
    "~=": _with("poisson-prove~=0.5.1"),
    "no bound": _with("poisson-prove"),
    "a marker that is not S2's": _with('poisson-prove>=0.5.1; python_version < "3.15"'),
    "a platform marker": _with('poisson-prove>=0.5.1; sys_platform == "darwin"'),
    "an extra of the tool": _with("poisson-prove[agent]>=0.5.1"),
    "an address": _with("poisson-prove @ https://example.invalid/p.whl"),
    "a floor that is no version": _with("poisson-prove>=banana"),
    "the demo with no bound": _with(DEMO, DEMO),
    "a harness requirement with ~=": _with("openai~=3.60", "openai"),
    "a harness requirement with no bound": _with("httpx", "httpx"),
    "a harness requirement with a cap": _with("requests>=2.34,<3", "requests"),
}


@not_on_3_14
@pytest.mark.parametrize("why", list(NOT_READ))
def test_f2_29_a_requirement_in_a_form_that_is_not_read_fails_the_labs_own_line(box: Box, why: str) -> None:
    box.world(requires=NOT_READ[why])
    ran = box.doctor()
    assert ran.code == 1, ran.said
    assert value(ran.out, "poisson labs") == f"{lab_version()} · {s5.LAB_UNREADABLE}"
    assert the_step(box) == s5.step("lab")
    assert facts(box)["ready"] is False and "Traceback" not in ran.err


@not_on_3_14
def test_f2_29_with_no_metadata_of_the_lab_it_says_the_same(box: Box) -> None:
    box.world(lab=False)
    ran = box.doctor()
    assert ran.code == 1 and value(ran.out, "poisson labs") == f"{lab_version()} · {s5.LAB_UNREADABLE}"


@not_on_3_14
def test_f2_29_a_line_an_extra_brings_is_skipped_whatever_its_form(box: Box) -> None:
    box.world(requires=[*s5.lab_requires(), 'anything~=1.0,!=1.5; extra == "odd"', 'other @ https://example.invalid/x.whl ; extra == "odd"'])
    ran = box.doctor()
    assert ran.code == 0 and value(ran.out, "poisson labs") == lab_version()


@not_on_3_14
def test_f2_29_the_forms_section_2_1_writes_are_read_with_or_without_spaces(box: Box) -> None:
    spaced = [one.replace(">=", " >= ").replace("==", " == ").replace(";", " ;") for one in s5.lab_requires()]
    box.world(requires=spaced)
    assert box.doctor().code == 0
    assert facts(box)["tools"][PROVE]["floor"] == FLOORS[PROVE]


# --- F2.30 ----------------------------------------------------------------------------------------

#: Pairs in the tested-with table's form, lower first.
ORDER = [
    ("0.5.0a1", "0.5.0"), ("0.5.0", "0.5.0.post1"), ("0.5.0.post1", "0.5.1"), ("0.9.0", "0.10.0"),
    ("0.5.0a1", "0.5.0a2"), ("0.5.0a9", "0.5.0b1"), ("0.5.0b2", "0.5.0rc1"), ("0.5.0rc3", "0.5.0"),
    ("0.5.0.dev1", "0.5.0a1"), ("0.5.0.dev1", "0.5.0"), ("0.5.0a1.dev2", "0.5.0a1"), ("0.5.0.post1.dev1", "0.5.0.post1"),
    ("0.5.0", "0.5.0.post1.dev1"), ("0.5.0.post1", "0.5.0.post2"), ("0.5.0.post9", "0.5.0.post10"), ("0.5", "0.5.1"),
    ("0.9.9", "1.0.0"), ("2.0", "10.0"), ("0.5.0a2", "0.5.0a10"), ("1", "1.0.1"), ("0.99.0", "0.100.0"),
]  # fmt: skip
SAME = [("0.5", "0.5.0"), ("1", "1.0.0"), ("0.5.0", "0.5.0"), ("0.5.0a1", "0.5a1")]


@not_on_3_14
@pytest.mark.parametrize("lower,higher", ORDER, ids=[f"{a} < {b}" for a, b in ORDER])
def test_f2_30_versions_are_ordered_as_section_2_2_says(box: Box, lower: str, higher: str) -> None:
    box.world(tools={PROVE: lower}, floors={PROVE: higher}, tested={PROVE: higher})
    assert facts(box)["tools"][PROVE]["state"] == "too_old", f"{lower} is not read as below {higher}"
    box.world(tools={PROVE: higher}, floors={PROVE: lower}, tested={PROVE: higher})
    assert facts(box)["tools"][PROVE]["state"] == "ok"
    box.world(tools={PROVE: higher}, floors={PROVE: lower}, tested={PROVE: lower})
    assert facts(box)["tools"][PROVE]["state"] == "newer_than_tested", f"{higher} is not read as above {lower}"
    box.world(tools={PROVE: lower}, floors={PROVE: lower}, tested={PROVE: higher})
    assert facts(box)["tools"][PROVE]["state"] == "ok"


@not_on_3_14
@pytest.mark.parametrize("one,other", SAME, ids=[f"{a} = {b}" for a, b in SAME])
def test_f2_30_two_spellings_of_one_version_are_the_same(box: Box, one: str, other: str) -> None:
    for found, bound in ((one, other), (other, one)):
        box.world(tools={PROVE: found}, floors={PROVE: bound}, tested={PROVE: bound})
        assert facts(box)["tools"][PROVE]["state"] == "ok"


@not_on_3_14
def test_f2_30_0_10_0_is_newer_than_0_9_0_on_the_screen(box: Box) -> None:
    box.world(tools={PROVE: "0.10.0"}, floors={PROVE: "0.9.0"}, tested={PROVE: "0.10.0"})
    ran = box.doctor()
    assert (ran.code, value(ran.out, PROVE)) == (0, "0.10.0")
    box.world(tools={PROVE: "0.9.0"}, floors={PROVE: "0.10.0"})
    assert value(box.doctor().out, PROVE) == "0.9.0 · poisson-labs needs 0.10.0 or later"


# --- F2.31 ----------------------------------------------------------------------------------------

#: A requirement of Break's on Prove, with whether Prove 0.9.3 meets it.
FITS = {
    "poisson-prove==0.9.3": True, "poisson-prove==0.9.2": False, "poisson-prove!=0.9.3": False,
    "poisson-prove!=0.9.2": True, "poisson-prove>=0.9.3": True, "poisson-prove>=0.9.4": False,
    "poisson-prove<=0.9.3": True, "poisson-prove<=0.9.2": False, "poisson-prove>0.9.2": True,
    "poisson-prove>0.9.3": False, "poisson-prove<0.9.4": True, "poisson-prove<0.9.3": False,
    "poisson-prove~=0.9.0": True, "poisson-prove~=0.9.4": False, "poisson-prove~=0.8": True,
    "poisson-prove~=0.8.0": False, "poisson-prove~=1.0": False, "poisson-prove>=0.5,<1": True,
    "poisson-prove>=0.5,<0.9": False, "poisson-prove>=0.5,!=0.9.3": False, "poisson-prove >= 0.5, < 1": True,
    "poisson-prove>=0.10": False, "poisson-prove<0.10": True,
}  # fmt: skip


@not_on_3_14
@pytest.mark.parametrize("entry", list(FITS))
def test_f2_31_each_operator_is_read(box: Box, entry: str) -> None:
    box.world(needs={BREAK: ["rich>=14.2.0", entry]})
    held = facts(box)["tools"][BREAK]
    assert held["state"] == ("ok" if FITS[entry] else "no_fit"), entry
    assert held["unchecked"] == []
    if not FITS[entry]:
        assert value(box.doctor().out, BREAK) == s5.tool_value("no_fit", BREAK, found=VERSIONS[BREAK], needs=entry, other=VERSIONS[PROVE])


@not_on_3_14
@pytest.mark.parametrize("other", [name for name in s5.TWELVE if name != BREAK])
def test_f2_31_an_entry_naming_any_of_the_twelve_is_checked(box: Box, other: str) -> None:
    assert len(s5.TWELVE) == 12 == len(set(s5.TWELVE))
    box.world(needs={BREAK: [f"{other}==99.0.0"]})
    assert facts(box)["tools"][BREAK]["state"] == "no_fit"


@not_on_3_14
def test_f2_31_an_entry_naming_anything_else_is_not(box: Box) -> None:
    box.world(needs={BREAK: ["rich==99.0.0", "numpy<1", "poisson-contract-tests==99"]})
    held = facts(box)["tools"][BREAK]
    assert (held["state"], held["unchecked"]) == ("ok", [])


@not_on_3_14
def test_f2_31_the_line_names_the_first_unmet_requirement_only(box: Box) -> None:
    box.world(needs={BREAK: ["poisson-prove>=0.1", "poisson-trace==0.1.0a1", "poisson-prove==0.1.3", "mcp==1.0.0"]})
    line = value(box.doctor().out, BREAK)
    assert line == s5.tool_value("no_fit", BREAK, found=VERSIONS[BREAK], needs="poisson-trace==0.1.0a1", other=VERSIONS[TRACE])
    assert "0.1.3" not in line and "mcp" not in line


@not_on_3_14
@pytest.mark.parametrize("entry", ['poisson-prove==0.1.3; python_version < "3.10"', 'poisson-prove==0.1.3; extra == "prove"',
                                   'poisson-prove==0.1.3 ; sys_platform == "win32"'])  # fmt: skip
def test_f2_31_an_entry_with_a_marker_is_skipped(box: Box, entry: str) -> None:
    box.world(needs={TASKS: [entry]})
    held = facts(box)["tools"][TASKS]
    assert (held["state"], held["unchecked"]) == ("ok", [])


OTHER_FORMS = ["poisson-prove[agent]>=0.1", "poisson-prove===0.9.3", "poisson-prove==0.9.*",
               "poisson-prove @ https://example.invalid/p.whl", "poisson-prove>=banana"]  # fmt: skip


@not_on_3_14
def test_f2_31_an_entry_in_another_form_is_listed_as_unchecked_and_does_not_fail(box: Box) -> None:
    box.world(needs={BREAK: ["poisson-prove>=0.1", *OTHER_FORMS]})
    ran = box.doctor()
    assert ran.code == 0 and value(ran.out, BREAK) == VERSIONS[BREAK]
    held = facts(box)["tools"][BREAK]
    assert held["state"] == "ok" and held["unchecked"] == OTHER_FORMS
    assert facts(box)["ready"] is ends_ready(ran.out)


@not_on_3_14
def test_f2_31_an_unchecked_entry_does_not_hide_one_that_is_not_met(box: Box) -> None:
    box.world(needs={BREAK: [OTHER_FORMS[0], "poisson-prove==0.1.3"]})
    held = facts(box)["tools"][BREAK]
    assert held["state"] == "no_fit" and held["unchecked"] == [OTHER_FORMS[0]]


# --- F2.32 ----------------------------------------------------------------------------------------

RECORDED = {name: Script(record=True) for name in TOOLS}
SIX = {"PATH", "HOME", "TMPDIR", "LANG", "LC_ALL", "NO_COLOR"}


@not_on_3_14
@pytest.mark.parametrize("json_flag", [(), ("--json",)], ids=["the screen", "--json"])
def test_f2_32_each_version_command_is_the_environments_own_script_with_version(box: Box, json_flag: tuple[str, ...]) -> None:
    s5.fresh_env(box)
    box.world(scripts=RECORDED)
    log = s5.decoys(box)
    ran = box.doctor(*json_flag, form="script")
    assert ran.code == 0, ran.said
    runs = s5.tool_runs(box)
    assert sorted(run["tool"] for run in runs) == sorted(TOOLS)
    for run in runs:
        assert run["argv"] == [str(box.env.scripts / run["tool"]), "--version"], run["argv"]
        assert run["stdin_null"] is True, "standard input was not closed"
        assert os.path.realpath(run["cwd"]) == os.path.realpath(box.project)
    assert not log.exists(), f"a script found on PATH was run: {log.read_text() if log.exists() else ''}"


@not_on_3_14
@pytest.mark.parametrize("form", ["script", "module"])
def test_f2_32_a_version_command_never_gets_the_persons_standard_input(box: Box, form: str) -> None:
    box.world(scripts=RECORDED)
    ran = s5.run_bytes(box, box.command(form, ("doctor",)), given=b"what the person typed\n")
    assert ran.code == 0, ran.err
    assert len(ran.runs) == 5
    assert [run["tool"] for run in ran.runs if run["stdin_null"] is not True] == [], "a version command got the person's standard input"


@not_on_3_14
def test_f2_32_the_scripts_are_started_as_argument_lists_with_no_shell(box: Box) -> None:
    box.world(scripts=RECORDED)
    box.doctor(form="script")
    started = [argv for argv in box.programs() if os.path.basename(argv[0]) != "git"]
    assert sorted(os.path.basename(argv[0]) for argv in started) == sorted(TOOLS)
    for argv in started:
        assert len(argv) == 2 and argv[1] == "--version" and os.path.isabs(argv[0]), argv
    assert not [e for e in box.audit("program") if e["event"] in ("os.system", "os.fork", "os.forkpty", "pty.spawn")]


@not_on_3_14
@pytest.mark.parametrize("more", [{}, {"LANG": "en_GB.UTF-8"}, {"LANG": "en_GB.UTF-8", "LC_ALL": "C"}],
                         ids=["neither set", "LANG set", "both set"])  # fmt: skip
def test_f2_32_a_version_command_gets_only_section_4_2s_six_variables(box: Box, more: dict[str, str]) -> None:
    box.world(scripts=RECORDED)
    person = {"POISSON_LAB_HOME": str(box.outside), "VIRTUAL_ENV": "/somewhere", "PYTHONSTARTUP": "/x.py", "F5_MINE": "1", **more}
    ran = box.doctor(form="script", env=person)
    assert ran.code == 0, ran.said
    given = box.environ(person)
    for run in s5.tool_runs(box):
        env = run["env"]
        assert set(env) == {"PATH", "HOME", "TMPDIR", "NO_COLOR", *more}, sorted(env)
        assert env["NO_COLOR"] == "1"
        for key in ("PATH", "HOME", "TMPDIR", *more):
            assert env[key] == given[key], key
    assert len(s5.tool_runs(box)) == 5


@not_on_3_14
def test_f2_32_with_dir_the_commands_run_in_the_folder_acted_in(box: Box) -> None:
    box.world(scripts=RECORDED)
    box.doctor("--dir", str(box.project), form="script", cwd=box.outside)
    assert {os.path.realpath(run["cwd"]) for run in s5.tool_runs(box)} == {os.path.realpath(box.project)}


@not_on_3_14
def test_f2_32_a_tool_that_hangs_gives_no_start_in_about_sixty_seconds(box: Box) -> None:
    # The wait is 60 seconds: a tool's first start on a cold machine imports numeric libraries
    # and took longer than 10.
    box.world(scripts={PROVE: Script(sleep=120)})
    began = time.monotonic()
    ran = box.doctor(form="script")
    took = time.monotonic() - began
    assert 59 <= took < 75, f"doctor took {took:.1f} seconds"
    assert ran.code == 1
    assert value(ran.out, PROVE) == s5.tool_value("no_start", PROVE, found=VERSIONS[PROVE], why="time")
    for name in (TRACE, TASKS, BREAK):
        assert value(ran.out, name) == VERSIONS[name]


@not_on_3_14
def test_f2_32_five_tools_that_hang_end_within_one_wait(box: Box) -> None:
    # The five are started together, so five that hang cost one wait of 60 seconds, not five.
    box.world(scripts={name: Script(sleep=120) for name in TOOLS})
    began = time.monotonic()
    ran = box.doctor("--json", form="script")
    took = time.monotonic() - began
    assert took < 75, f"doctor took {took:.1f} seconds with five tools hanging"
    doc, _ = one_document(ran.out)
    assert {doc["tools"][name]["state"] for name in TOOLS} == {"no_start"}
    assert ran.code == 1


@not_on_3_14
def test_f2_32_a_tool_that_answers_with_another_version_says_so(box: Box) -> None:
    box.world(scripts={PROVE: Script(says=f"{PROVE} 0.5.1 (Python 3.12.7)")})
    ran = box.doctor(form="script")
    assert value(ran.out, PROVE) == f"{VERSIONS[PROVE]} · its command answered with another version (0.5.1)"


@not_on_3_14
def test_f2_32_a_tool_that_is_missing_is_not_started(box: Box) -> None:
    box.world(tools={PROVE: None}, scripts=RECORDED)
    (box.env.scripts / PROVE).write_text("#!/bin/sh\ntouch '%s'\n" % (box.harness / "ran"), encoding="utf-8")
    (box.env.scripts / PROVE).chmod(0o755)
    box.doctor(form="script")
    assert not (box.harness / "ran").exists()
    assert sorted(run["tool"] for run in s5.tool_runs(box)) == sorted(set(TOOLS) - {PROVE})


# --- F2.33 ----------------------------------------------------------------------------------------

KEYS = {
    "ANTHROPIC_API_KEY": f"sk-ant-{MARK}-a", "OPENAI_API_KEY": f"sk-{MARK}-o", "POISSON_API_KEY": f"psn_{MARK}_p",
    "AWS_SECRET_ACCESS_KEY": f"{MARK}aws", "GITHUB_TOKEN": f"ghp_{MARK}", "MY_OWN_SECRET": f"{MARK}-mine",
    "OLLAMA_HOST": f"http://{MARK}.invalid", "PIP_INDEX_URL": f"https://user:{MARK}@example.invalid/simple",
}  # fmt: skip


def recording_git(box: Box) -> Path:
    log = box.harness / "git-env.log"
    (box.bin / "git").write_text(f"#!/bin/sh\n/usr/bin/env >> '{log}'\nprintf '%s\\n' 'git version 2.48.1'\n", encoding="utf-8")
    (box.bin / "git").chmod(0o755)
    return log


@not_on_3_14
@pytest.mark.parametrize("json_flag", [(), ("--json",)], ids=["the screen", "--json"])
@pytest.mark.parametrize("health", ["everything healthy", "prove not starting", "the demo missing"])
def test_f2_33_no_key_shaped_marker_reaches_a_child_or_is_printed(box: Box, health: str, json_flag: tuple[str, ...]) -> None:
    given = dict(HEALTH[health][0])
    given["scripts"] = {**RECORDED, **({PROVE: Script(record=True, code=3)} if "scripts" in given else {})}
    box.world(**given)
    git_log = recording_git(box)
    SCENES["installed"][0](box)
    ran = box.doctor(*json_flag, form="script", env=KEYS)
    assert MARK not in ran.said
    runs = s5.tool_runs(box)
    assert len(runs) == 5
    for run in runs:
        assert MARK not in repr(run["env"]) and MARK not in repr(run["argv"]), run["tool"]
        assert not set(KEYS) & set(run["env"])
    assert git_log.exists(), "git was not started"
    assert MARK not in git_log.read_text(encoding="utf-8"), "a marker reached git"


@not_on_3_14
def test_f2_33_the_recording_sees_a_marker_that_is_passed_on(box: Box) -> None:
    """The check can fail: a child started with the person's environment holds the markers."""
    import subprocess

    box.world(scripts=RECORDED)
    subprocess.run([str(box.env.scripts / PROVE), "--version"], env=box.environ(KEYS), capture_output=True, timeout=60, check=True)
    (run,) = s5.tool_runs(box)
    assert MARK in repr(run["env"])


# --- F2.34 ----------------------------------------------------------------------------------------


def started(box: Box) -> list[list[str]]:
    return sorted([os.path.basename(argv[0]), *argv[1:]] for argv in box.programs())


EVERY = sorted([["git", "version"], *([name, "--version"] for name in TOOLS)])


@not_on_3_14
@pytest.mark.parametrize("json_flag", [(), ("--json",)], ids=["the screen", "--json"])
@pytest.mark.parametrize("scene", list(SCENES))
def test_f2_34_doctor_starts_git_version_and_the_five_version_commands_and_nothing_else(
    box: Box, scene: str, json_flag: tuple[str, ...]
) -> None:
    SCENES[scene][0](box)
    has_git = (box.bin / "git").exists()
    ran = box.doctor(*json_flag, form="script")
    assert ran.code == 0, ran.said
    wanted = EVERY if has_git else [argv for argv in EVERY if argv[0] != "git"]
    assert [argv for argv in started(box) if argv[0] != "git" or has_git] == wanted
    assert box.git_runs() == (["version"] if has_git else [])


@not_on_3_14
@pytest.mark.parametrize("health", list(HEALTH))
def test_f2_34_whatever_is_wrong_it_starts_no_other_program(box: Box, health: str) -> None:
    box.world(**HEALTH[health][0])
    SCENES["installed"][0](box)
    box.doctor(form="script")
    for argv in started(box):
        assert argv in EVERY, f"doctor started {argv}"
    assert ["git", "version"] in started(box)


@not_on_3_14
def test_f2_34_it_calls_no_tools_own_doctor(box: Box) -> None:
    box.world(scripts=RECORDED)
    SCENES["installed"][0](box)
    box.doctor(form="script")
    box_runs = s5.tool_runs(box)
    assert [run["argv"][1:] for run in box_runs] == [["--version"]] * 5
    assert not any("doctor" in run["argv"] for run in box_runs)


# --- F2.35 ----------------------------------------------------------------------------------------


@not_on_3_14
@pytest.mark.parametrize("json_flag", [(), ("--json",)], ids=["the screen", "--json"])
@pytest.mark.parametrize("health", ["everything healthy", "prove missing", "the demo missing", "the lab's requirements unreadable"])
def test_f2_35_with_every_connection_made_to_raise_the_output_is_unchanged(box: Box, health: str, json_flag: tuple[str, ...]) -> None:
    box.world(**HEALTH[health][0])
    SCENES["installed"][0](box)
    free = box.doctor(*json_flag, form="script")
    barred = box.doctor(*json_flag, form="script", env={"F2_NO_NETWORK": "1"})
    assert (barred.code, barred.out, barred.err) == (free.code, free.out, free.err)
    assert box.audit("network") == []
    # There is no address file here, so the local server is not asked: it is said to be stopped.
    if json_flag:
        assert one_document(barred.out)[0]["server"]["state"] == "stopped"
    else:
        assert value(barred.out, "local server") == "stopped · poisson up"


class StandInServer:
    """A stand-in for the local server on the loopback address: it answers the two calls
    `doctor` makes, and keeps the path of every call it was sent."""

    def __init__(self) -> None:
        import http.server
        import threading

        asked = self.asked = []

        class Answer(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802 - the base class's name
                asked.append(self.path)
                body = {"/api/v1/health": {"schema": "poisson.api.health/1", "ok": True, "started_at": "2026-12-08T09:30:00Z"},
                        "/api/v1/contract": {"schema": "poisson.api.contract/1", "contract": "1.3",
                                             "backend": {"name": "poisson-labs", "version": "0.1.0a1"}}}.get(self.path)  # fmt: skip
                raw = json.dumps(body or {}).encode()
                self.send_response(200 if body else 404)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def log_message(self, *args: object) -> None:
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Answer)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def standing(box: Box) -> Any:
    """A stand-in local server, and the address file that names it in the lab's home."""
    server = StandInServer()
    folder = box.home / ".poisson" / "lab"
    folder.mkdir(parents=True, mode=0o700)
    (folder / "service.address").write_text(f"http://127.0.0.1:{server.port}/api/v1\n", encoding="utf-8")
    yield server
    server.close()


@not_on_3_14
@pytest.mark.parametrize("json_flag", [(), ("--json",)], ids=["the screen", "--json"])
@pytest.mark.parametrize("health", ["everything healthy", "prove missing", "the demo missing", "the lab's requirements unreadable"])
def test_f2_35_with_a_local_server_on_loopback_only_its_address_is_called_and_the_output_is_the_same(
    box: Box, standing: Any, health: str, json_flag: tuple[str, ...]
) -> None:
    box.world(**HEALTH[health][0])
    SCENES["installed"][0](box)
    free = box.doctor(*json_flag, form="script")
    calls = len(standing.asked)
    assert set(standing.asked) == {"/api/v1/health", "/api/v1/contract"}, "the stand-in server was not asked"
    barred = box.doctor(*json_flag, form="script", env={"F2_ONLY_LOOPBACK": f"127.0.0.1:{standing.port}"})
    assert (barred.code, barred.out, barred.err) == (free.code, free.out, free.err)
    assert len(standing.asked) == 2 * calls, "under the bar the server was not asked as it was without it"
    assert [event for event in box.audit("network") if event["event"] == "f2.refused"] == [], "another address was tried"
    if json_flag:
        assert one_document(barred.out)[0]["server"]["state"] == "running"
    else:
        assert value(barred.out, "local server") == f"running at localhost:{standing.port} since 09:30 UTC · contract 1.3"


@not_on_3_14
def test_f2_35_with_a_local_server_and_every_connection_made_to_raise_it_is_said_not_to_answer(box: Box, standing: Any) -> None:
    # The check can fail: the same server, with its own address barred too, is not reached.
    SCENES["installed"][0](box)
    ran = box.doctor(form="script", env={"F2_NO_NETWORK": "1"})
    assert value(ran.out, "local server") == f"not answering at localhost:{standing.port} · poisson up"
    assert standing.asked == []


def test_f2_35_the_loopback_bar_lets_one_address_through_and_no_other(tmp_path: Path) -> None:
    # The check can fail: under the bar a connection to any other address, loopback or not, and
    # any other name lookup, raises before anything is sent.
    import subprocess
    import sys

    here, other = StandInServer(), StandInServer()
    code = (
        "import socket, sys\n"
        "def tried(host, port):\n"
        "    try:\n"
        "        socket.create_connection((host, port), timeout=2).close()\n"
        "        return 'through'\n"
        "    except OSError as error:\n"
        "        return str(error)\n"
        "print(tried('127.0.0.1', int(sys.argv[1])))\n"
        "print(tried('127.0.0.1', int(sys.argv[2])))\n"
        "print(tried('localhost', int(sys.argv[1])))\n"
        "print(tried('192.0.2.1', 80))\n"
        "print(tried('example.invalid', 80))\n"
    )
    try:
        ran = subprocess.run([sys.executable, "-c", code, str(here.port), str(other.port)], capture_output=True, text=True, timeout=60,
                             cwd=tmp_path, env={"PATH": "/usr/bin:/bin", "PYTHONPATH": str(Path(__file__).parent / "f2_site"),
                                                "F2_ONLY_LOOPBACK": f"127.0.0.1:{here.port}"})  # fmt: skip
    finally:
        here.close()
        other.close()
    assert ran.stdout.splitlines() == ["through", *["F2's tests allow no network"] * 4], ran.stdout + ran.stderr


@not_on_3_14
def test_f2_35_no_child_is_handed_a_way_to_the_network(box: Box) -> None:
    """A child gets no proxy, no index address and no host of the person's: only the few
    variables a tool needs to start are handed on."""
    box.world(scripts=RECORDED)
    box.doctor(form="script", env={"HTTPS_PROXY": "http://proxy.invalid:1", "ALL_PROXY": "socks5://proxy.invalid:1",
                                   "PIP_INDEX_URL": "https://example.invalid/simple", "UV_INDEX_URL": "https://example.invalid"})
    for run in s5.tool_runs(box):
        assert not [key for key in run["env"] if "PROXY" in key.upper() or "INDEX" in key.upper()]


ONLINE = ["--online", "--offline", "--network", "--check", "--fix", "--refresh", "--upgrade", "--yes", "--pypi"]


@not_on_3_14
@pytest.mark.parametrize("flag", ONLINE)
def test_f2_35_doctor_takes_no_option_but_stage_1s(box: Box, flag: str) -> None:
    before = box.picture()
    for line in ((flag,), ("--json", flag), (f"{flag}=1",)):
        ran = box.doctor(*line, env={"F2_NO_NETWORK": "1"})
        assert (ran.code, ran.out) == (2, ""), ran.said
        assert box.audit("network") == [] and box.programs() == []
    assert box.picture() == before


@not_on_3_14
def test_f2_35_doctors_help_names_no_other_option(box: Box) -> None:
    ran = box.run("doctor", "--help")
    named = set(re.findall(r"(?<![A-Za-z0-9_-])(--[a-z][a-z-]*|-[a-z])(?![A-Za-z0-9_-])", ran.out))
    assert named <= {"--json", "--dir", "--help", "-h"}, named


# --- F2.36 ----------------------------------------------------------------------------------------


def folders(box: Box) -> dict[str, tuple[int, int, int]]:
    """Every file of the environment and of what is installed, with its size, mode and time."""
    seen = {}
    for top in (box.env.top, box.harness / "installed"):
        for at, dirs, files in os.walk(top):
            for name in (*dirs, *files):
                path = Path(at) / name
                info = path.lstat()
                seen[str(path)] = (info.st_size, info.st_mode, info.st_mtime_ns)
    return seen


@not_on_3_14
@pytest.mark.parametrize("json_flag", [(), ("--json",)], ids=["the screen", "--json"])
@pytest.mark.parametrize("health", list(HEALTH))
def test_f2_36_doctor_writes_nothing_anywhere(box: Box, health: str, json_flag: tuple[str, ...]) -> None:
    s5.fresh_env(box)
    box.world(**HEALTH[health][0])
    SCENES["installed"][0](box)
    before, around = box.picture(), folders(box)
    box.doctor(*json_flag, form="script")
    assert box.picture() == before
    assert folders(box) == around, "the environment, a tool's folder or the demo's was written to"
    assert box.audit("write") == [] and box.audit("file") == []
    assert list(box.tmp.iterdir()) == []


def tool_modules(modules: list[str]) -> list[str]:
    return [name for name in modules if s5.tool_package(name)]


@not_on_3_14
@pytest.mark.parametrize("json_flag", [(), ("--json",)], ids=["the screen", "--json"])
@pytest.mark.parametrize("health", ["everything healthy", "prove missing", "prove not starting", "tasks with a version that could not be read"])
def test_f2_36_doctor_imports_no_tools_package(box: Box, health: str, json_flag: tuple[str, ...]) -> None:
    box.world(**HEALTH[health][0])
    box.doctor(*json_flag)
    loaded = box.modules()
    assert "poisson_labs.cli" in loaded
    assert tool_modules(loaded) == []


@not_on_3_14
def test_f2_36_the_harness_sees_a_tools_package_that_is_imported(box: Box) -> None:
    """The check can fail."""
    import subprocess

    probe = box.harness / "probe.py"
    probe.write_text("import poisson_prove, poisson_break\nprint(poisson_prove.__version__)\n", encoding="utf-8")
    done = subprocess.run([str(box.env.python), str(probe)], env=box.environ(), cwd=str(box.project), capture_output=True, timeout=60)
    assert done.stdout.decode().strip() == VERSIONS[PROVE], done.stderr.decode("utf-8", "replace")
    assert tool_modules(box.modules()) == ["poisson_break", "poisson_prove"]


# --- F2.37 ----------------------------------------------------------------------------------------

STAGE_3_KEYS = ["schema", "ready", "poisson_labs", "python", "poisson_graph", "downstream", "mcp", "git", "server",
                "folder", "poisson_toml", "system", "here", "repos", "accepted_at", "changed_since", "recorded_runs",
                "coding_agents", "other_poisson_first"]  # fmt: skip


@not_on_3_14
@pytest.mark.parametrize("scene", ["an empty folder", "installed"])
@pytest.mark.parametrize("health", list(HEALTH))
def test_f2_37_json_is_the_22_fields_in_order_with_schema_first(box: Box, health: str, scene: str) -> None:
    box.world(**HEALTH[health][0])
    SCENES[scene][0](box)
    ran = box.doctor("--json")
    doc, keys = one_document(ran.out)
    assert keys == [*STAGE_3_KEYS, "tools", "demo", "installer"]
    assert len(keys) == 22 and sorted(keys) == sorted(DOCTOR_KEYS)
    assert doc["schema"] == DOCTOR_SCHEMA and ran.err == ""
    assert list(doc["tools"]) == list(TOOLS)
    for name in TOOLS:
        held = doc["tools"][name]
        assert list(held) == s5.TOOL_KEYS and len(held) == 7, name
        assert held["state"] in (s5.TASKS_STATES if name == TASKS else s5.STATES)
        assert held["ready"] is (held["state"] in s5.READY_STATES)
        assert (held["next"] is None) is held["ready"]
        assert held["next"] is None or (isinstance(held["next"], str) and held["next"].strip() == held["next"] != "")
        assert held["version"] is None or isinstance(held["version"], str)
        assert held["floor"] is None or isinstance(held["floor"], str)
        assert held["tested"] is None or isinstance(held["tested"], str)
        assert isinstance(held["unchecked"], list) and all(isinstance(one, str) for one in held["unchecked"])
        assert (held["version"] is None) is (held["state"] in ("missing", "wrong_python"))
    assert list(doc["demo"]) == s5.DEMO_KEYS and doc["demo"]["state"] in s5.DEMO_STATES
    assert doc["installer"] in s5.INSTALLERS


@not_on_3_14
def test_f2_37_stage_1s_fields_keep_their_meaning_beside_tools(box: Box) -> None:
    SCENES["installed"][0](box)
    doc = facts(box)
    assert (doc["poisson_graph"], doc["downstream"], doc["mcp"]) == (UPSTREAM, True, MCP)
    assert doc["tools"][UP] == s5.tool_entry(UPSTREAM, FLOORS[UP], UPSTREAM)
    assert doc["server"]["state"] == "stopped"
    assert doc["coding_agents"] == {name: True for name in CLIENTS}
    box.world(upstream=None, mcp=None)
    doc = facts(box)
    assert (doc["poisson_graph"], doc["downstream"], doc["mcp"]) == (None, False, None)


@not_on_3_14
def test_f2_37_the_whole_of_tools_and_demo_when_everything_is_healthy(box: Box) -> None:
    doc = facts(box)
    assert doc["tools"] == {name: s5.tool_entry(installed(name), FLOORS[name], installed(name)) for name in TOOLS}
    assert doc["tools"][PROVE] == {"version": VERSIONS[PROVE], "floor": FLOORS[PROVE], "tested": VERSIONS[PROVE],
                                   "state": "ok", "unchecked": [], "ready": True, "next": None}  # fmt: skip
    assert doc["demo"] == {"version": s5.DEMO_VERSION, "needs": s5.DEMO_VERSION, "state": "ok", "system": s5.DEMO_SYSTEM}
    assert doc["installer"] == "pip"


@not_on_3_14
@pytest.mark.parametrize("scene", list(SCENES))
@pytest.mark.parametrize("health", ["everything healthy", "one tool newer than tested", "prove missing", "the demo incomplete"])
def test_f2_37_ready_is_true_exactly_when_the_screen_ends_ready(box: Box, health: str, scene: str) -> None:
    given, fails = HEALTH[health]
    make, ready_here = SCENES[scene]
    box.world(**given)
    make(box)
    assert facts(box)["ready"] is ends_ready(box.doctor().out) is (ready_here and not fails)


# --- F2.38 ----------------------------------------------------------------------------------------

TEN = ["schema", "poisson_labs", "poisson_graph", "mcp", "python", *s5.VERSION_ADDED]


def version_doc(box: Box, **how: Any) -> tuple[dict[str, Any], list[str]]:
    ran = box.run("version", "--json", **how)
    assert (ran.code, ran.err) == (0, ""), ran.said
    return one_document(ran.out)


@not_on_3_14
def test_f2_38_version_json_holds_stage_1s_keys_and_the_five(box: Box) -> None:
    doc, keys = version_doc(box)
    assert keys == TEN
    assert doc == {
        "schema": "poisson.cli.version/1", "poisson_labs": lab_version(), "poisson_graph": UPSTREAM, "mcp": MCP,
        "python": s5.python_version(), "poisson_prove": VERSIONS[PROVE], "poisson_trace": VERSIONS[TRACE],
        "poisson_tasks": VERSIONS[TASKS], "poisson_break": VERSIONS[BREAK], "poisson_labs_demo": s5.DEMO_VERSION,
    }  # fmt: skip


@not_on_3_14
def test_f2_38_one_that_is_not_installed_is_null(box: Box) -> None:
    box.world(upstream=None, mcp=None, tools={name: None for name in TOOLS[:4]}, demo=None)
    doc, keys = version_doc(box)
    assert keys == TEN
    assert [doc[key] for key in TEN[2:4] + TEN[5:]] == [None] * 7
    box.world(tools={PROVE: None, TRACE: "banana"}, demo=Demo(version="0.2.0"))
    doc, _ = version_doc(box)
    assert (doc["poisson_prove"], doc["poisson_trace"], doc["poisson_labs_demo"]) == (None, "banana", "0.2.0")


@not_on_3_14
@pytest.mark.parametrize("form", ["call", "script", "module"])
@pytest.mark.parametrize("line", [("version",), ("--version",), ("version", "--json")])
def test_f2_38_version_loads_no_tool_and_starts_no_program(box: Box, line: tuple[str, ...], form: str) -> None:
    box.world(scripts=RECORDED)
    before = box.picture()
    ran = box.run(*line, form=form, env={"F2_NO_NETWORK": "1"})
    assert ran.code == 0, ran.said
    loaded = box.modules()
    assert tool_modules(loaded) == []
    # A package and what is under it: `poisson_graph.downstream` sits inside `poisson_graph`.
    assert [name for name in loaded if any(name == p or name.startswith(p + ".") for p in ("mcp", "poisson_graph.downstream", "poisson_labs_demo"))] == []
    assert box.programs() == [] and s5.tool_runs(box) == [] and box.git_runs() == []
    assert box.audit("network") == [] and box.picture() == before


@not_on_3_14
def test_f2_38_the_line_stays_the_name_and_the_version(box: Box) -> None:
    for given in ({}, {"tools": {PROVE: None}, "demo": None}, {"lab": False}):
        box.world(**given)
        ran = box.run("version")
        assert (ran.code, ran.out, ran.err) == (0, f"poisson-labs {lab_version()}\n", "")


# --- F2.39: Python 3.14 ---------------------------------------------------------------------------


@only_on_3_14
def test_f2_39_on_3_14_tasks_reads_wrong_pythons_words_and_the_rest_are_ok(box: Box) -> None:
    box.world(tools={TASKS: None})
    ran = box.doctor()
    assert ran.code == 1, ran.said
    assert value(ran.out, TASKS) == f"not installed · Tasks needs Python 3.11 to 3.13, and this is {s5.python_version()}"
    told = facts(box)["tools"]
    assert told[TASKS]["state"] == "wrong_python"
    for name in (PROVE, TRACE, BREAK, UP):
        assert told[name]["state"] == "ok"
    assert last_line(ran.out) == f"{NOT_READY}  " + s5.step("wrong_python", both=[TASKS])
    assert facts(box)["ready"] is False


@only_on_3_14
def test_f2_39_on_3_14_two_marked_tools_read_wrong_pythons_words(box: Box) -> None:
    box.world(tools={TRACE: None, TASKS: None}, markers=s5.TWO_MARKED)
    ran = box.doctor()
    assert ran.code == 1, ran.said
    for name in s5.TWO_MARKED:
        assert value(ran.out, name) == f"not installed · {s5.PRODUCT[name]} needs Python 3.11 to 3.13, and this is {s5.python_version()}"
    told = facts(box)["tools"]
    for name in s5.TWO_MARKED:
        assert told[name] == s5.tool_entry(None, FLOORS[name], s5.above(FLOORS[name]), "wrong_python",
                                           next=s5.tool_next("wrong_python", both=[TRACE, TASKS]))
    for name in (PROVE, BREAK, UP):
        assert told[name]["state"] == "ok"
    assert last_line(ran.out) == f"{NOT_READY}  " + s5.step("wrong_python", both=[TRACE, TASKS])
    assert facts(box)["ready"] is False


@only_on_3_14
def test_f2_39_on_3_14_the_step_names_both_tools_once_in_each_form(box: Box) -> None:
    assert s5.step("wrong_python", both=[TRACE, TASKS]) == (
        "poisson-trace and poisson-tasks need Python 3.11 to 3.13. run: python3.13 -m venv .venv-poisson && "
        f".venv-poisson/bin/pip install{PRE} poisson-labs")  # fmt: skip
    for how in s5.MADE_BY:
        installer, receipt, form = s5.MADE_BY[how]
        s5.fresh_env(box, receipt=receipt)
        box.world(installer=installer, tools={TRACE: None, TASKS: None}, markers=s5.TWO_MARKED)
        last = last_line(box.doctor().out)
        assert last == f"{NOT_READY}  " + s5.step("wrong_python", form, both=[TRACE, TASKS])
        assert last.count("Python 3.11 to 3.13") == 1


@only_on_3_14
def test_f2_39_on_3_14_wrong_python_is_the_first_row_whatever_else_holds(box: Box) -> None:
    # The states are tried in order. A marked tool that is there all the same is still left out.
    box.world(scripts={TRACE: Script(record=True)}, markers=s5.TWO_MARKED)
    told = facts(box)["tools"]
    assert told[TRACE]["state"] == told[TASKS]["state"] == "wrong_python"
    assert [run for run in s5.tool_runs(box) if run["tool"] == TRACE] == [], "a tool left out by its marker was started"


@only_on_3_14
def test_f2_39_on_3_14_only_a_marked_requirement_is_wrong_python(box: Box) -> None:
    box.world(tools={TRACE: None, TASKS: None}, markers=(TRACE,))
    told = facts(box)["tools"]
    assert (told[TRACE]["state"], told[TASKS]["state"]) == ("wrong_python", "missing")
    last = last_line(box.doctor().out)
    assert re.fullmatch(re.escape(f"{NOT_READY}  poisson-trace need") + "s? " + re.escape(
        s5.step("wrong_python", both=[TRACE]).split(" needs ", 1)[1]), last), last
    box.world(tools={PROVE: None, TRACE: None, TASKS: None}, markers=s5.TWO_MARKED)
    assert last_line(box.doctor().out) == f"{NOT_READY}  " + s5.step("missing", name=PROVE, floor=FLOORS[PROVE])


@only_on_3_14
def test_f2_39_on_3_14_a_wrong_python_tool_comes_in_its_lines_order_among_the_steps(box: Box) -> None:
    box.world(tools={TRACE: None, TASKS: None, BREAK: None}, demo=None, markers=s5.TWO_MARKED)
    assert last_line(box.doctor().out) == f"{NOT_READY}  " + s5.step("wrong_python", both=[TRACE, TASKS])
