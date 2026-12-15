"""F4.28 to F4.31: teaching, `/help`, `/doctor` and the home prompt."""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from pathlib import Path

import pytest
from f4_model import DOCTOR_LINES, NO_MODEL_HOME
from packaging.version import Version

from poisson_labs._tested import TESTED
from f4_support import (
    HEADLINE,
    HERE_COMMAND,
    KEYS,
    LEARNED,
    LISTED,
    ONE_LINES,
    RAN,
    SENTENCES,
    Box,
    LabEnv,
    Terminal,
    after_home,
    answered,
    in_order,
    lab_version,
    make_env,
    refused,
    said,
    slash_words,
    squeeze,
    unlisted,
)
from f4_words import LEARN

TRUE = {"COLORTERM": "truecolor"}
NOTE = LEARN["downstream"]
LATER_ITEMS = ("baseline", "conversation", "comparison", "verdict", "where runs die", "runs die")
HINT_NO_MODEL = "type / for commands · /model adds a model"
HINT_MODEL = "ask about a change, or type /"


def ready(box: Box, *entries: object) -> Box:
    box.setup()
    box.file("prompts/refunds.md")
    box.f7(*(entries or (answered(),)))
    return box


# --- F4.28 ----------------------------------------------------------------------------------------


def learn_lines(text: str) -> list[str]:
    return said(after_home(text))


def test_f4_28_learn_lists_only_the_item_whose_command_is_listed(box: Box) -> None:
    ran = box.script("/learn")
    lines = learn_lines(ran.out)
    items = [line for line in lines if "not yet" in line or re.search(r"\bdone\b", line)]
    assert len(items) == 1, f"/learn lists {len(items)} items, where it should list one:\n{ran.out}"
    assert "downstream" in items[0] and "not yet" in items[0] and "/downstream" in items[0]
    for later in LATER_ITEMS:
        assert later not in after_home(ran.out).lower(), f"/learn names {later!r}, whose command is not listed"
    assert unlisted(after_home(ran.out)) == []


def test_f4_28_an_item_is_done_once_its_answer_has_been_shown(box: Box) -> None:
    ready(box)
    ran = box.script("/learn", "/downstream prompts/refunds.md", "/learn")
    first, last = (line for line in learn_lines(ran.out) if "/downstream" in line and ("not yet" in line or re.search(r"\bdone\b", line)))
    assert "not yet" in first and "not yet" not in last and re.search(r"\bdone\b", last)
    again = box.script("/learn")
    assert re.search(r"\bdone\b", again.out) and "not yet" not in again.out, "what was learned was not kept"


def test_f4_28_the_note_prints_before_the_items_first_answer_and_the_progress_line_after(box: Box) -> None:
    ready(box)
    ran = box.script("/downstream prompts/refunds.md")
    text = after_home(ran.out)
    in_order(squeeze(text), ["downstream prompts/refunds.md, as a file", squeeze(NOTE), squeeze(HEADLINE), *SENTENCES, RAN, LEARNED])
    assert squeeze(text).count(squeeze(NOTE)) == 1
    note_line = next(line for line in text.splitlines() if NOTE[:40] in line)
    assert re.match(r"\s*learn\s{2,}", note_line), f"the note does not carry the word learn: {note_line!r}"
    assert not re.search(r"\d", NOTE)


def test_f4_28_the_note_prints_once_per_user(box: Box) -> None:
    ready(box, answered(), answered(), answered(), answered())
    ran = box.script("/downstream prompts/refunds.md", "/downstream", "/downstream --pr")
    assert squeeze(ran.out).count(squeeze(NOTE)) == 1 and ran.out.count(LEARNED) == 1, "the note or its progress line came twice"
    assert ran.out.count(HEADLINE) == 3
    later = box.script("/downstream prompts/refunds.md")
    assert NOTE[:40] not in later.out and LEARNED not in later.out, "the note came again in a later session"
    elsewhere = box.outside / "another-system"
    elsewhere.mkdir()
    there = box.script("/downstream", cwd=elsewhere)
    assert HEADLINE in there.out and NOTE[:40] not in there.out and LEARNED not in there.out, "the note came again in another folder"


def test_f4_28_a_refusal_is_not_the_items_answer(box: Box) -> None:
    ready(box, refused(), answered())
    ran = box.script("/downstream", "/learn", "/downstream prompts/refunds.md")
    refusal, answer = after_home(ran.out).split("not yet", 1)
    assert NOTE[:40] not in refusal and LEARNED not in refusal
    assert NOTE[:40] in answer and LEARNED in answer


def test_f4_28_a_routed_answer_teaches_too(box: Box) -> None:
    ready(box)
    box.model(route=[{"command": "/downstream", "args": []}], word=[{"sentences": None}])
    ran = box.script("what does this reach")
    in_order(squeeze(ran.out), [squeeze(NOTE), squeeze(HEADLINE), LEARNED])


def test_f4_28_learn_off_stops_the_notes_and_the_choice_is_kept(box: Box) -> None:
    ready(box, answered(), answered())
    off = box.script("/learn off", "/downstream prompts/refunds.md")
    assert off.code == 0 and HEADLINE in off.out
    assert NOTE[:40] not in off.out and LEARNED not in off.out, "/learn off did not stop the notes"
    assert (box.state / "learn.json").is_file()
    later = box.script("/downstream")
    assert HEADLINE in later.out and NOTE[:40] not in later.out, "the choice was not kept for the next session"


def test_f4_28_learn_on_brings_the_notes_back_and_the_choice_is_kept(box: Box) -> None:
    ready(box)
    box.script("/learn off")
    box.script("/learn on")
    ran = box.script("/downstream prompts/refunds.md")
    in_order(squeeze(ran.out), [squeeze(NOTE), squeeze(HEADLINE), LEARNED])


def test_f4_28_on_a_terminal_the_note_and_the_progress_line_are_dim(box: Box) -> None:
    ready(box)
    with box.terminal(env=TRUE, cols=120, rows=40) as term:
        term.home()
        term.submit("/downstream prompts/refunds.md")
        rows = term.screen.cells()
        texts = term.screen.lines()
        term.leave()
    for mark in (NOTE[:40], LEARNED):
        at = next(i for i, text in enumerate(texts) if mark in text)
        start = texts[at].index(mark)
        assert all(cell.look.dim for cell in rows[at][start : start + len(mark)] if cell.ch != " "), f"{mark!r} is not dim"


# --- F4.29 ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("how", ["a script", "plain lines", "a terminal"])
def test_f4_29_help_prints_exactly_the_listed_commands_with_their_one_lines_and_the_keys(box: Box, how: str) -> None:
    if how == "a script":
        text = after_home(box.script("/help").out)
    elif how == "plain lines":
        text = after_home(box.plain("/help").out)
    else:
        with box.terminal(env=TRUE, cols=100, rows=40) as term:
            term.home()
            term.submit("/help")
            text = after_home("\n".join(term.screen.logical()))
            term.leave()
            text = text.split("─")[0]
    lines = [line for line in text.splitlines() if not line.lstrip().startswith(("›", ">"))]
    text = "\n".join(lines)
    in_order(squeeze(text), [squeeze(f"{command} {ONE_LINES[command]}") for command in LISTED])
    for command in LISTED:
        held = [line for line in lines if re.search(rf"(?<![\w/]){command}(?![\w-])\s{{2,}}{re.escape(ONE_LINES[command])}\s*$", line)]
        assert len(held) == 1, f"{command} is not on one line with its one line:\n{text}"
    assert sorted(set(slash_words(text))) == sorted(LISTED), "help names a command that is not listed, or leaves one out"
    assert unlisted(text) == []
    for key in KEYS:
        assert re.search(rf"(?<![\w-]){key}(?![\w-])", text), f"help does not name the key {key}"


def test_f4_29_the_keys_are_one_block_under_the_commands(box: Box) -> None:
    lines = after_home(box.script("/help").out).splitlines()
    last_command = max(i for i, line in enumerate(lines) if ONE_LINES["/exit"] in line)
    with_keys = [i for i, line in enumerate(lines) if any(re.search(rf"(?<![\w-]){key}(?![\w-])", line) for key in KEYS)]
    assert min(with_keys) > last_command, "the keys are not after the commands"
    assert all(lines[i].strip() for i in range(min(with_keys), max(with_keys) + 1)), "the keys are not one block"


def test_f4_29_help_is_the_same_with_a_model_in_use(box: Box) -> None:
    without = after_home(box.script("/help").out)
    box.model(route=[{"command": "none", "args": []}])
    assert after_home(box.script("/help").out) == without


# --- F4.30 ----------------------------------------------------------------------------------------

SCENES = ("an empty folder", "a setup file", "a setup file, from a subfolder")

#: `doctor`'s checks, by the label each line starts with, in the order it prints them: the lab's
#: own lines, Graph in its old place, the four other tools and the demo after it, then the SDK,
#: git and the local server.
CHECKS = ("poisson labs", "python", "poisson-graph", "poisson-prove", "poisson-trace", "poisson-tasks",
          "poisson-break", "the demo", "mcp sdk", "git", "local server")  # fmt: skip
#: The tools whose version command `doctor` starts, from the environment's script folder.
TOOL_COMMANDS = ("poisson-prove", "poisson-trace", "poisson-tasks", "poisson-break", "poisson-graph")
DEMO_SYSTEM = "airline-agents"
TAPES_A_SIDE = 3


def _lab_needs() -> tuple[dict[str, str], str]:
    """Each tool's floor and the demo's one version, as the installed lab's own metadata writes
    them, so the stand-ins below are always the ones this lab asks for."""
    from importlib import metadata

    floors: dict[str, str] = {}
    demo = ""
    for line in metadata.requires("poisson-labs") or ():
        if "extra ==" in line:
            continue
        held = re.match(r"\s*([A-Za-z0-9_.-]+)\s*(>=|==)\s*([0-9][0-9A-Za-z.]*)", line)
        if held is None:
            continue
        name, op, version = held.group(1).lower().replace("_", "-"), held.group(2), held.group(3)
        if name == "poisson-labs-demo" and op == "==":
            demo = version
        elif name in TOOL_COMMANDS and op == ">=":
            floors[name] = version
    assert sorted(floors) == sorted(TOOL_COMMANDS) and demo, f"the installed lab's requirements: {floors}, demo {demo!r}"
    return floors, demo


def _installed_graph() -> str:
    from importlib import metadata

    return metadata.version("poisson-graph")


def _write_scripts(env: LabEnv) -> None:
    """A version command for each of the five tools in the environment's script folder, printing
    its name and the version installed: the floor the lab asks for, Graph's own for Graph."""
    floors, _ = _lab_needs()
    versions = {**floors, "poisson-graph": _installed_graph()}
    for name in TOOL_COMMANDS:
        script = env.top / "bin" / name
        script.write_text(f"#!/bin/sh\nprintf '%s\\n' '{name} {versions[name]}'\n", encoding="utf-8")
        script.chmod(0o755)


def everything_installed(box: Box) -> Box:
    """Stand-ins for what one install brings, so that `doctor` finds every check passing: the four
    tools at the floors the lab asks for (Tasks with its tokenizer file), Graph at the version the
    tests' own Python has installed, as its module is the one doctor asks, and the demo at its one
    version with its manifest and every recorded reply it names. The version commands are the environment's
    (`_write_scripts`)."""
    floors, demo = _lab_needs()
    versions = {**floors, "poisson-graph": _installed_graph()}
    box.tools(**{name.removeprefix("poisson-"): versions[name] for name in TOOL_COMMANDS})
    assert box._tools is not None
    tokenizer = box._tools / "poisson_tasks" / "data" / "o200k_base.tiktoken"
    tokenizer.parent.mkdir(parents=True)
    tokenizer.write_bytes(b"a stand-in for the tokenizer file\n")
    extras = box.harness / "extras"
    info = extras / f"poisson_labs_demo-{demo}.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(f"Metadata-Version: 2.1\nName: poisson-labs-demo\nVersion: {demo}\n", encoding="utf-8")
    package = extras / "poisson_labs_demo"
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    sides = {}
    for side in ("base", "change"):
        (package / "tapes" / side).mkdir(parents=True)
        tapes = []
        for at in range(TAPES_A_SIDE):
            file = f"{at:016x}.jsonl.gz"
            (package / "tapes" / side / file).write_bytes(b"{}\n")
            tapes.append({"file": file})
        sides[side] = {"tree": {"commit": "0" * 40}, "count": TAPES_A_SIDE, "tapes": tapes}
    manifest = {"schema": "poisson.demo/1", "system": DEMO_SYSTEM, "sides": sides}
    (package / "demo.json").write_text(json.dumps(manifest), encoding="utf-8")
    return box


@pytest.fixture(scope="module")
def installed_env(tmp_path_factory: pytest.TempPathFactory) -> LabEnv:
    """An environment of the module's own, with the five tools' version commands in its script
    folder, so they reach no other module's tests."""
    env = make_env(tmp_path_factory.mktemp("f4-doctor-env") / "env")
    _write_scripts(env)
    return env


@pytest.fixture
def installed_box(tmp_path: Path, installed_env: LabEnv) -> Box:
    """A machine the chat has opened on before, with every check of `doctor` passing."""
    made = Box(tmp_path, installed_env)
    made.seen()
    return everything_installed(made)


def scene(box: Box, name: str):  # type: ignore[no-untyped-def]
    if name != "an empty folder":
        box.setup()
    if "subfolder" in name:
        below = box.project / "agent"
        below.mkdir()
        return below
    return box.project


def tool_is_ready(label: str, fact: str) -> None:
    """A tool's line in one of the two states `doctor` counts as ready: its version alone, or its
    version followed by doctor's note that it is newer than this lab was tested with, naming the
    tested-with version. Every other state writes something else after the version (too old, does
    not fit, does not start, Tasks' tokenizer not fetched) or no version at all."""
    version = r"[0-9][0-9A-Za-z.]*"
    held = re.fullmatch(
        rf"{label}\s+(?P<version>{version})"
        rf"(?: · newer than this poisson-labs was tested with \((?P<tested>{version})\))?"
        r"(?:\s+downstream: yes)?",
        fact,
    )
    assert held is not None, f"a tool is not ready: {fact!r}"
    if held["tested"] is not None:
        assert held["tested"] == TESTED[label], f"doctor names another tested-with version than the lab's: {fact!r}"
        assert Version(held["version"]) > Version(held["tested"]), f"a tool said to be newer than tested is not: {fact!r}"


def checks_in_order(facts: Sequence[str]) -> None:
    """Each of `doctor`'s checks is on a line of its own, in the order `doctor` gives them, and
    every tool and the demo is found ready (`tool_is_ready`)."""
    labels = [next((label for label in CHECKS if fact == label or fact.startswith(label + " ")), None) for fact in facts]
    shown = [label for label in labels if label is not None]
    assert shown[: len(CHECKS)] == list(CHECKS), "doctor's checks, in its order:\n" + "\n".join(facts)
    for fact, label in zip(facts, labels):
        if label in TOOL_COMMANDS:
            tool_is_ready(label, fact)
        elif label == "the demo":
            assert fact.endswith(f"· {DEMO_SYSTEM}, every recorded reply present"), f"the demo is not ready: {fact!r}"


@pytest.mark.parametrize("name", SCENES)
def test_f4_30_doctor_prints_what_poisson_doctor_prints_for_the_folder_then_f8s_lines(installed_box: Box, name: str) -> None:
    box = installed_box
    where = scene(box, name)
    doctor = box.script(args=("doctor",), cwd=where)
    assert doctor.code == 0, doctor.said
    facts = [line.strip() for line in doctor.lines if line.strip()]
    assert len(facts) >= 8 and (facts[-1].startswith("not ready") or facts[-1].startswith("ready"))
    checks_in_order(facts)
    ran = box.script("/doctor", cwd=where)
    assert ran.code == 0, ran.said
    lines = said(after_home(ran.out))
    assert lines == [*facts, *(line.strip() for line in DOCTOR_LINES)], "it is not doctor's facts in doctor's words, then F8's lines"


def test_f4_30_with_dir_it_is_about_that_folder(box: Box) -> None:
    box.setup()
    doctor = box.script(args=("doctor", "--dir", str(box.project)), cwd=box.outside)
    ran = box.script("/doctor", args=("--dir", str(box.project)), cwd=box.outside)
    assert said(after_home(ran.out))[: -len(DOCTOR_LINES)] == [line.strip() for line in doctor.lines if line.strip()]
    assert "system cs-agents" in ran.out


@pytest.mark.parametrize("name", SCENES)
def test_f4_30_doctor_starts_git_version_and_the_tools_version_commands_and_changes_nothing(installed_box: Box, name: str) -> None:
    box = installed_box
    where = scene(box, name)
    for trap in ("poisson", "ollama", "pip", "uv", "sh", "python", "python3"):
        program = box.bin / trap
        program.write_text(f"#!/bin/sh\necho ran >> '{box.harness / 'ran.log'}'\n", encoding="utf-8")
        program.chmod(0o755)
    before = box.picture()
    ran = box.script("/doctor", "/doctor", cwd=where)
    assert ran.code == 0, ran.said
    started = box.programs()
    scripts = str(box.env.top / "bin")
    for argv in started:
        if argv[0].rsplit("/", 1)[-1] in TOOL_COMMANDS:
            assert argv[0].rsplit("/", 1)[0] == scripts, f"a tool's command was not taken from the script folder: {argv}"
    programs = sorted([argv[0].rsplit("/", 1)[-1], *argv[1:]] for argv in started)
    wanted = sorted([["git", "version"], *([name, "--version"] for name in TOOL_COMMANDS)] * 2)
    assert programs == wanted, f"doctor started {programs}"
    assert box.git_runs() == ["version", "version"]
    assert not (box.harness / "ran.log").exists()
    assert box.picture() == before, "/doctor changed something"
    assert not [path for path in box.writes() if not box.inside(box.xdg, path)], "/doctor wrote outside the chat's own files"


def test_f4_30_doctor_asks_f8_for_its_lines_and_makes_no_model_call(box: Box) -> None:
    box.model(route=[{"command": "none", "args": []}])
    ran = box.script("/doctor")
    assert len(box.model_asked("doctor_lines")) == 1
    assert box.model_asked("route") == [] and box.model_asked("word") == [] and box.model_asked("pull") == []
    assert [line.strip() for line in ran.lines if line.strip()][-3:] == [line.strip() for line in DOCTOR_LINES]


# --- F4.31 ----------------------------------------------------------------------------------------


def home_lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()][:3]


@pytest.mark.parametrize("how", ["a script", "plain lines", "a terminal with NO_COLOR"])
@pytest.mark.parametrize("setup", [True, False], ids=["a setup file", "no setup file"])
def test_f4_31_the_home_prompt_is_the_banner_f5s_folder_line_and_f8s_model_line(box: Box, setup: bool, how: str) -> None:
    if setup:
        box.setup()
    if how == "a script":
        text = box.script().out
    elif how == "plain lines":
        text = box.plain().out
    else:
        with box.terminal(env={"NO_COLOR": "1"}, cols=200) as term:
            term.quiet()
            text = term.text()
            term.leave()
    name, folder, model = home_lines(text)
    assert name == f"poisson labs  {lab_version()}"
    tail = "poisson.toml found, system cs-agents" if setup else "no poisson.toml here"
    assert folder in (f"this folder  ~/work/cs-agents · {tail}", f"this folder  {box.project} · {tail}"), folder
    assert model == NO_MODEL_HOME


def test_f4_31_the_model_line_is_whatever_f8_gives(box: Box) -> None:
    box.model(name="some-model:7b", where="through Example's API")
    ran = box.script()
    assert home_lines(ran.out)[2] == "words: some-model:7b through Example's API"
    asked = box.model_asked("choose")
    assert asked and asked[0]["state_dir"] == str(box.state) and asked[0]["environ"] is True
    assert len(box.model_asked("home_line")) == 1


def test_f4_31_on_a_terminal_the_prompt_follows_the_two_lines(box: Box) -> None:
    box.setup()
    with box.terminal(env=TRUE) as term:
        term.home()
        lines = term.screen.window()
        folder = next(i for i, line in enumerate(lines) if line.startswith("this folder  "))
        assert lines[folder + 1] == NO_MODEL_HOME
        prompt = term.prompt_row()
        assert prompt is not None and prompt > folder + 1
        assert not [line for line in lines[folder + 2 : prompt] if line.strip() and set(line.strip()) != {"─"}], "something is between the home lines and the prompt"


def hint(term: Terminal) -> str:
    return term.typed()


def test_f4_31_the_ghost_hint_with_no_model(box: Box) -> None:
    with box.terminal(env=TRUE) as term:
        term.home()
        assert hint(term) == HINT_NO_MODEL
        row = term.screen.grid[term.prompt_row()]  # type: ignore[index]
        text = "".join(cell.ch for cell in row)
        start = text.index(HINT_NO_MODEL)
        assert all(cell.look.dim for cell in row[start : start + len(HINT_NO_MODEL)] if cell.ch != " "), "the hint is not dim"
        term.type("x")
        term.quiet()
        assert term.typed() == "x", "the hint did not give way to what was typed"
        term.key("backspace")
        term.quiet()
        assert hint(term) == HINT_NO_MODEL


def test_f4_31_the_ghost_hint_with_a_model(box: Box) -> None:
    box.model(route=[{"command": "none", "args": []}])
    with box.terminal(env=TRUE) as term:
        term.home()
        assert hint(term) == HINT_MODEL


def test_f4_31_the_ghost_hint_is_the_last_answers_next_when_there_is_one(box: Box) -> None:
    ready(box)
    with box.terminal(env=TRUE) as term:
        term.home()
        term.submit("what does this reach")
        assert hint(term) == "Enter runs /downstream"
        term.key("enter")
        term.quiet()
        assert hint(term) == HINT_NO_MODEL, "an answer with no next still offers one"
        term.submit("tell me about the model")
        assert hint(term) == "Enter runs /model"
        term.submit("/help")
        assert hint(term) == HINT_NO_MODEL


def test_f4_31_the_ghost_hint_never_offers_a_next_that_is_no_slash_command(box: Box) -> None:
    """F7's next step can be a shell command: it is printed, and the ghost hint never offers it."""
    ready(box, refused(), answered(whole=False, lines=[{"sentence": SENTENCES[0], "next": HERE_COMMAND}]))
    with box.terminal(env=TRUE, rows=40) as term:
        term.home()
        for line in ("/downstream", "/downstream prompts/refunds.md"):
            term.submit(line)
            assert HERE_COMMAND in term.text()
            assert hint(term) == HINT_NO_MODEL, f"the hint offers {hint(term)!r}"


def test_f4_31_the_input_area_is_a_hairline_the_prompt_and_a_status_line(box: Box) -> None:
    """A hairline across the width, the prompt, and under it the folder acted in with
    the home folder as a tilde and the model in use."""
    for model, name in ((False, "no model"), (True, "stand-in-4b")):
        if model:
            box.model(route=[{"command": "none", "args": []}])
        with box.terminal(env=TRUE, cols=80) as term:
            term.home()
            lines = term.screen.window()
            prompt = term.prompt_row()
            assert prompt is not None and lines[prompt].startswith("›")
            assert lines[prompt - 1] == "─" * 80, "no hairline across the width above the prompt"
            status = [line for line in lines[prompt + 1 :] if line.strip()]
            assert len(status) == 1 and "~/work/cs-agents" in status[0] and name in status[0], f"the status line reads {status}"
            hair = term.screen.grid[prompt - 1]
            assert all(cell.look.dim for cell in hair), "the hairline is not dim"
            row = lines.index(status[0])
            assert all(cell.look.dim for cell in term.screen.grid[row] if cell.ch.strip()), "the status line is not dim"
