"""F4.1 to F4.5: how `poisson` alone opens. On a terminal the chat; into a pipe plain lines; a
script when input is not a terminal; `--help` and `--dir`; what it connects to and what it
loads."""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from f4_model import DOCTOR_LINES, NO_MODEL_HOME
from f4_support import (
    BARS,
    HEADLINE,
    LISTED,
    ONE_LINES,
    RAN,
    SENTENCES,
    SETUP_HEADER,
    Box,
    answered,
    controls,
    in_order,
    lab_version,
    squeeze,
)

#: A session's lines, and the facts they print, in the order they are printed.
SESSION = ("/help", "/downstream prompts/refunds.md", "/doctor", "/learn", "what does this reach")


def session_facts() -> list[str]:
    return [
        f"poisson labs  {lab_version()}",
        "this folder",
        NO_MODEL_HOME,
        *[f"{command} {ONE_LINES[command]}" for command in LISTED],
        "downstream prompts/refunds.md, as a file",
        HEADLINE,
        *SENTENCES,
        "refunds-prompt",
        "refund_request",
        RAN,
        "poisson.toml found · system cs-agents",
        *DOCTOR_LINES,
        "/downstream",
        "I have no model to read that with. Closest command: /downstream. Add one with /model.",
    ]


def ready(box: Box) -> Box:
    box.setup()
    box.file("prompts/refunds.md")
    box.f7(answered())
    return box


def facts_hold(text: str) -> None:
    in_order(squeeze(text), [squeeze(fact) for fact in session_facts()])


# --- F4.1 -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("form", ["script", "module"])
def test_f4_1_on_a_terminal_poisson_alone_opens_the_chat(box: Box, form: str) -> None:
    ready(box)
    with box.terminal(form=form) as term:
        term.home()
        assert term.child.poll() is None, "it printed and left: no chat is open"
        assert f"poisson labs  {lab_version()}" in term.text()
        assert term.prompt_row() is not None, "no prompt is drawn"
        term.submit("/help")
        for command in LISTED:
            assert ONE_LINES[command] in term.text()
        assert term.leave() == 0


def test_f4_1_it_waits_for_a_line_and_answers_each(box: Box) -> None:
    ready(box)
    with box.terminal() as term:
        term.home()
        for line in SESSION:
            term.submit(line)
        assert term.leave() == 0
        facts_hold(term.text())


def test_f4_1_with_output_not_a_terminal_it_writes_plain_lines(box: Box) -> None:
    ready(box)
    ran = box.plain(*SESSION, env={"COLORTERM": "truecolor"})
    assert ran.code == 0, ran.said
    assert "\x1b" not in ran.said and controls(ran.said.replace("\r\n", "\n")) == [], "an escape sequence was written"
    assert not set(BARS) & set(ran.out), "the bars were written into a pipe"
    facts_hold(ran.out)


@pytest.mark.parametrize("env", [{"NO_COLOR": "1"}, {"TERM": "dumb"}, {"NO_COLOR": "1", "TERM": "dumb"}], ids=str)
def test_f4_1_with_no_color_or_a_dumb_terminal_every_byte_is_free_of_escape_sequences(box: Box, env: dict[str, str]) -> None:
    ready(box)
    with box.terminal(env={"COLORTERM": "truecolor", **env}) as term:
        term.quiet()
        for line in SESSION:
            term.submit(line)
        assert term.leave() == 0
        assert b"\x1b" not in term.raw and b"\x9b" not in term.raw, "an escape sequence was written"
        assert b"\x08" not in term.raw, "something was rubbed out in place"
        assert b"\r" not in term.raw.replace(b"\r\n", b""), "a line was redrawn in place"
        assert not set(BARS) & set(term.text()), "the bars were drawn without colour"
        facts_hold(term.text())


@pytest.mark.parametrize("how", ["output a pipe", "NO_COLOR", "TERM=dumb"])
def test_f4_1_on_a_first_run_too_every_byte_is_free_of_escape_sequences(new: Box, how: str) -> None:
    if how == "output a pipe":
        ran = new.plain("n", "/help", env={"COLORTERM": "truecolor"})
        assert ran.code == 0, ran.said
        written = ran.said.encode("utf-8")
        text = ran.out
    else:
        env = {"NO_COLOR": "1"} if how == "NO_COLOR" else {"TERM": "dumb"}
        with new.terminal(env={"COLORTERM": "truecolor", **env}) as term:
            term.wait_for("[y/N]")
            term.submit("n")
            term.submit("/help")
            assert term.leave() == 0
            written, text = term.raw, term.text()
    assert b"\x1b" not in written and b"\x9b" not in written, "an escape sequence was written"
    assert not set("▀▄█") & set(text), "the fish was drawn"
    in_order(squeeze(text), [f"poisson labs  {lab_version()}".replace("  ", " "), SETUP_HEADER, "Pull it now? [y/N]", "this folder", "/exit leave the chat"])


def test_f4_1_an_empty_no_color_is_not_set(box: Box) -> None:
    ready(box)
    with box.terminal(env={"NO_COLOR": ""}) as term:
        term.home()
        assert b"\x1b[" in term.raw, "the chat is not drawn"
        assert term.leave() == 0


def test_f4_1_the_facts_come_in_the_same_order_however_it_is_run(box: Box) -> None:
    ready(box)
    seen = {}
    with box.terminal() as term:
        term.home()
        for line in SESSION:
            term.submit(line)
        term.leave()
        seen["a terminal"] = term.text()
    box.f7(answered())
    seen["plain lines"] = box.plain(*SESSION).out
    with box.terminal(env={"NO_COLOR": "1"}) as term:
        term.quiet()
        for line in SESSION:
            term.submit(line)
        term.leave()
        seen["a terminal with NO_COLOR"] = term.text()
    for how, text in seen.items():
        try:
            facts_hold(text)
        except AssertionError as error:
            raise AssertionError(f"on {how}: {error}") from None


# --- F4.2 -----------------------------------------------------------------------------------------


def test_f4_2_with_input_not_a_terminal_each_line_is_one_turn_answered_in_plain_lines(box: Box) -> None:
    ready(box)
    ran = box.script(*SESSION)
    assert ran.code == 0, ran.said
    assert ran.err == ""
    assert controls(ran.out) == [], "an escape sequence or a control character was written"
    facts_hold(ran.out)
    # /doctor asks the downstream layer once what this checkout is called, when no name is recorded.
    assert len(box.f7_asked()) == 2, "one line was not one turn"


@pytest.mark.parametrize("form", ["call", "script", "module"])
def test_f4_2_end_of_input_exits_0(box: Box, form: str) -> None:
    ready(box)
    for lines in ((), ("/help",), ("/help", "/learn")):
        ran = box.script(*lines, form=form)
        assert ran.code == 0, ran.said
        assert ran.err == ""
        assert ran.lines[0] == f"poisson labs  {lab_version()}"


def test_f4_2_a_last_line_with_no_line_break_is_a_turn(box: Box) -> None:
    ran = box.script(text="/learn\n/help")
    assert ran.code == 0, ran.said
    assert ONE_LINES["/exit"] in ran.out


def test_f4_2_lines_after_exit_are_not_turns(box: Box) -> None:
    ready(box)
    ran = box.script("/exit", "/downstream prompts/refunds.md", "/help")
    assert ran.code == 0, ran.said
    assert box.f7_asked() == [] and ONE_LINES["/exit"] not in ran.out


@pytest.mark.parametrize("on_a_terminal", [False, True], ids=["output a pipe", "output a terminal"])
@pytest.mark.parametrize("first", [False, True], ids=["a later launch", "never opened here"])
def test_f4_2_no_prompt_text_and_no_banner_animation_is_written(new: Box, first: bool, on_a_terminal: bool) -> None:
    box = ready(new)
    if not first:
        box.seen()
    ran = box.script("what does this reach", "", "/learn", on_a_terminal=on_a_terminal, env={"COLORTERM": "truecolor"})
    assert ran.code == 0, ran.said
    assert "\x1b" not in ran.out and controls(ran.out) == [], "an escape sequence was written"
    assert not set("▀▄█" + BARS) & set(ran.out), "the fish or the bars were written"
    assert "─" not in ran.out, "the input area's hairline was written"
    assert HEADLINE in squeeze(ran.out), "the empty line did not run the answer's next"
    for hint in ("type / for commands", "ask about a change", "Enter runs"):
        assert hint not in ran.out, "the prompt's hint was written"
    assert not [line for line in ran.lines if line.strip() in ("›", ">")], "the prompt was written"
    assert "[y/N]" not in ran.out


def test_f4_2_script_mode_is_never_the_first_run(new: Box) -> None:
    """No setup step, no question, no first-run file, and every line read is
    a turn. The first launch at a terminal still gets its first run."""
    box = new
    ran = box.script("y", "/help", env={"COLORTERM": "truecolor"})
    assert ran.code == 0, ran.said
    assert SETUP_HEADER not in ran.out and "Pull it now" not in ran.out
    assert box.model_asked("first_run_step") == [] and box.model_asked("pull") == []
    assert not (box.state / "first-run").exists(), "a script used up the first run"
    assert "I have no model to read that with" in ran.out, "the line y was not a turn of its own"
    assert ONE_LINES["/exit"] in ran.out
    with box.terminal(env={"COLORTERM": "truecolor"}) as term:
        term.wait_for(SETUP_HEADER)


# --- F4.3 -----------------------------------------------------------------------------------------

#: The front door's command lines (F2), and the line the chat adds.
ALONE_COMMANDS = (
    "  poisson mcp install --for claude-code    add the lab's tools to your coding agent",
    "  poisson doctor                           what is installed, and whether this folder is ready",
    "  poisson version                          the versions",
    "  poisson --help",
)
CHAT_LINE = "  poisson                                  open the chat"


@pytest.mark.parametrize("flag", ["--help", "-h"])
@pytest.mark.parametrize("form", ["call", "script", "module"])
def test_f4_3_help_prints_section_3_1s_command_lines_and_the_chat_line(box: Box, flag: str, form: str) -> None:
    ran = box.script("/help", args=(flag,), form=form)
    assert ran.code == 0, ran.said
    assert ran.err == ""
    for line in (*ALONE_COMMANDS, CHAT_LINE):
        assert ran.lines.count(line) == 1, f"help does not hold the line {line!r} once:\n{ran.out}"
    assert ONE_LINES["/exit"] not in ran.out, "help opened the chat"
    assert box.model_asked() == [] and not box.chat_folder().exists(), "help opened the chat"


def test_f4_3_help_on_a_terminal_prints_and_leaves(box: Box) -> None:
    with box.terminal(args=("--help",)) as term:
        assert term.left() == 0
        assert CHAT_LINE.strip() in term.text() and term.prompt_row() is None


@pytest.mark.parametrize("how", ["absolute", "relative", "with an equals sign"])
def test_f4_3_dir_acts_in_that_folder(box: Box, how: str) -> None:
    ready(box)
    start = box.outside
    args = {
        "absolute": ("--dir", str(box.project)),
        "relative": ("--dir", "../home/work/cs-agents"),
        "with an equals sign": (f"--dir={box.project}",),
    }[how]
    before = box.picture(box.outside)
    ran = box.script("/downstream prompts/refunds.md", "/downstream", args=args, cwd=start)
    assert ran.code == 0, ran.said
    assert "poisson.toml found, system cs-agents" in ran.out, "the folder line is not about FOLDER"
    asked = box.f7_asked()
    assert [one["project"] for one in asked] == [str(box.project)] * 2
    assert asked[0]["question"]["files"] == [str(box.project / "prompts" / "refunds.md")]
    assert box.picture(box.outside) == before, "something was written where it was run"
    assert box.chat_folder(box.project).is_dir(), "the history is not kept under FOLDER's id"
    assert not box.chat_folder(start).exists()


def test_f4_3_without_dir_it_acts_in_the_folder_it_is_run_in(box: Box) -> None:
    box.f7(answered())
    ran = box.script("/downstream", cwd=box.outside)
    assert ran.code == 0, ran.said
    assert "no poisson.toml here" in ran.out
    assert box.f7_asked()[0]["project"] == str(box.outside)


def test_f4_3_dir_opens_the_chat_on_a_terminal(box: Box) -> None:
    ready(box)
    with box.terminal(args=("--dir", str(box.project)), cwd=box.outside) as term:
        term.home()
        assert "system cs-agents" in term.text()
        assert term.leave() == 0


@pytest.mark.parametrize("what", ["a folder that is not there", "a file"])
def test_f4_3_a_dir_that_is_not_a_folder_is_exit_2_with_one_line(box: Box, what: str) -> None:
    target = box.project / "missing" if what == "a folder that is not there" else box.file("a-file.txt")
    ran = box.script("/help", args=("--dir", str(target)))
    assert (ran.code, ran.out) == (2, ""), ran.said
    assert len(ran.err.splitlines()) == 1 and "Traceback" not in ran.err
    assert box.model_asked() == [], "the chat opened"


OTHER_FLAGS = [
    ("--bogus",),
    ("-x",),
    ("--json",),
    ("--yes",),
    ("--plain",),
    ("--no-color",),
    ("--model", "none"),
    ("--di", "."),
    ("--dir",),
    ("--dir", ".", "--bogus"),
    ("--dir", ".", "--json"),
    ("--dir", ".", "extra"),
    ("--dir", ".", "--dir", "."),
    ("--bogus", "--dir", "."),
]


@pytest.mark.parametrize("line", OTHER_FLAGS, ids=" ".join)
def test_f4_3_any_other_flag_on_poisson_alone_is_exit_2(box: Box, line: tuple[str, ...]) -> None:
    ready(box)
    ran = box.script("/help", args=line)
    assert (ran.code, ran.out) == (2, ""), ran.said
    assert len(ran.err.splitlines()) == 1 and ran.err.endswith("\n")
    assert ran.err.startswith("poisson") and "Traceback" not in ran.err
    assert box.model_asked() == [] and not box.chat_folder().exists(), "the chat opened"


@pytest.mark.parametrize("word", ["--bogus", "-x", "--json", "--yes", "--plain"])
def test_f4_3_an_unknown_flag_gets_f2s_line(box: Box, word: str) -> None:
    ran = box.script(args=(word,))
    assert ran.err == f'poisson: no option "{word}" here. the options are: --help, -h, --version\n'


# --- F4.4 -----------------------------------------------------------------------------------------

EVERY_FORM = (
    "/help",
    "/learn",
    "/doctor",
    "/downstream",
    "/downstream prompts/refunds.md",
    "/downstream booking-service",
    "/downstream --file prompts/refunds.md agent/tools.py",
    "/downstream --part booking-service",
    "/downstream --part booking-service --kind prompt",
    "/downstream --pr",
    "/downstream --pr main",
    "what does the refunds prompt reach",
    "did that make it worse",
    "/learn off",
    "/learn on",
)


def away(box: Box) -> list[str]:
    """Each call out of the last run that was not to this machine."""
    out = []
    for event in box.calls_out():
        whom = event["whom"]
        host = whom[0] if isinstance(whom, list) and whom else whom
        if event["event"] == "f4.refused":
            out.append(f"{event['event']}: {whom}")
        elif isinstance(host, str) and not (host in ("localhost", "::1", "") or host.startswith("127.") or host.startswith("/")):
            out.append(f"{event['event']}: {whom}")
    return out


@pytest.mark.parametrize("setup", [True, False], ids=["with a setup file", "with none"])
def test_f4_4_a_stage_2_session_connects_to_nothing_but_this_machine(box: Box, setup: bool) -> None:
    """With the real F7 asked every form of the question."""
    if setup:
        box.setup()
    box.file("prompts/refunds.md")
    box.file("agent/tools.py")
    ran = box.script(*EVERY_FORM, "/exit")
    assert ran.code == 0, ran.said
    # /doctor asks the downstream layer once what this checkout is called, when there is a setup
    # file and no name is recorded.
    assert len(box.f7_asked()) == 8 + (1 if setup else 0), "not every form of /downstream was asked"
    assert away(box) == []


def test_f4_4_on_a_terminal_too(box: Box) -> None:
    box.setup()
    box.file("prompts/refunds.md")
    with box.terminal() as term:
        term.home()
        for line in EVERY_FORM[:6]:
            term.submit(line)
        assert term.leave() == 0
    assert away(box) == []


def test_f4_4_on_a_first_run_too(new: Box) -> None:
    with new.terminal() as term:
        term.wait_for("[y/N]")
        term.submit("n")
        term.home()
        term.submit("/doctor")
        assert term.leave() == 0
    assert away(new) == []


@pytest.fixture
def signed_in_machine(tmp_path: Path) -> Iterator[Any]:
    """A machine of the tests of signing in (`tests/f3_login`): a keychain, a cloud and a clock of its own,
    and a guard that notes every address tried and refuses each that is not this machine's."""
    sys.path.append(str(Path(__file__).resolve().parents[1] / "f3_login"))
    import f3_support

    made = f3_support.Box(tmp_path / "machine")
    try:
        yield made
    finally:
        made.close()


@pytest.mark.parametrize("yes", [True, False], ids=["with a yes for this folder", "with none"])
def test_f4_4_signed_in_a_session_connects_to_this_machine_and_the_cloud_address_and_nothing_else(signed_in_machine: Any, yes: bool) -> None:
    """The three above hold signed out. Signed in, the one address more is the one the sign-in was made at,
    and all it is asked is to take the result that waited, where the person said yes to that; the lines
    typed send nothing."""
    from f3_support import END, host_port

    machine, cloud = signed_in_machine, signed_in_machine.cloud()
    lab = machine.lab()
    for name in ("prompts/refunds.md", "agent/tools.py"):
        (machine.project / name).parent.mkdir(exist_ok=True)
        (machine.project / name).write_text("one\n", encoding="utf-8")
    if yes:
        machine.sends(cloud)
    else:
        cloud.project("cs-agents-prod", "cs-agents", send=True)
        lab.set_send(True)
        machine.signed_in(cloud)
        machine.clock.advance(5)
        cloud.requests.clear()
    lab.made("cs-agents-compare-4")
    machine.clock.advance(5)
    ran = machine.at_terminal(typed=[*([] if yes else [END]), *(f"{line}\n" for line in EVERY_FORM), "/exit\n"], env={"TERM": "dumb"}, rest=END)
    assert ran.refused == []
    assert ran.reached == {("127.0.0.1", lab.port), *({host_port(cloud.address)} if yes else ())}
    assert [one.raw for one in cloud.requests] == ([lab.record("cs-agents-compare-4")] if yes else [])


def test_f4_4_the_harness_sees_a_call_out(box: Box) -> None:
    """The check above can fail: a child that calls another machine is seen to, and is refused;
    one that calls this machine is seen and let through."""
    probe = box.harness / "probe.py"
    probe.write_text(
        "import socket\n"
        "for address in (('192.0.2.1', 9), ('127.0.0.1', 9)):\n"
        "    try:\n"
        "        socket.create_connection(address, timeout=1)\n"
        "    except OSError:\n"
        "        pass\n"
        "try:\n"
        "    socket.getaddrinfo('example.invalid', 80)\n"
        "except OSError:\n"
        "    pass\n",
        encoding="utf-8",
    )
    box.audit_file.write_text("", encoding="utf-8")
    done = subprocess.run([str(box.env.python), str(probe)], env=box.environ(), cwd=str(box.project), capture_output=True, timeout=60)
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    gone = away(box)
    assert any("192.0.2.1" in one for one in gone) and any("example.invalid" in one for one in gone)
    assert not any("127.0.0.1" in one for one in gone)
    assert any(event["event"] == "socket.connect" and "127.0.0.1" in str(event["whom"]) for event in box.calls_out())


# --- F4.5 -----------------------------------------------------------------------------------------

HEAVY = ("mcp", "poisson_graph.downstream", "anthropic", "openai")


def heavy(modules: list[str]) -> list[str]:
    # Each package of HEAVY that is loaded, itself or anything under it: `poisson_graph.downstream`
    # sits inside `poisson_graph`.
    return sorted({package for name in modules for package in HEAVY if name == package or name.startswith(package + ".")})


@pytest.mark.parametrize("form", ["call", "script", "module"])
def test_f4_5_after_opening_and_help_nothing_heavy_is_loaded(box: Box, form: str) -> None:
    box.setup()
    ran = box.script("/help", form=form)
    assert ran.code == 0, ran.said
    loaded = box.modules()
    assert "poisson_labs.chat" in loaded, "the harness did not see the chat's own module"
    assert heavy(loaded) == []


def test_f4_5_on_a_terminal_too(box: Box) -> None:
    box.setup()
    with box.terminal() as term:
        term.home()
        term.submit("/help")
        term.type("/")
        term.quiet()
        term.key("backspace")
        assert term.leave() == 0
    assert "poisson_labs.chat" in box.modules()
    assert heavy(box.modules()) == []


def test_f4_5_with_a_model_in_use_too(box: Box) -> None:
    box.model(route=[{"command": "/help", "args": []}])
    ran = box.script("/help", "show me the commands")
    assert ran.code == 0, ran.said
    assert heavy(box.modules()) == []


def test_f4_5_the_downstream_package_is_loaded_after_downstream(box: Box) -> None:
    box.setup()
    box.file("prompts/refunds.md")
    ran = box.script("/help", "/downstream prompts/refunds.md")
    assert ran.code == 0, ran.said
    assert heavy(box.modules()) == ["poisson_graph.downstream"]


def test_f4_5_the_harness_sees_a_loaded_package(box: Box) -> None:
    """The check above can fail: a child that imports the four is seen to have."""
    probe = box.harness / "probe.py"
    probe.write_text("import mcp, poisson_graph.downstream, anthropic, openai\n", encoding="utf-8")
    done = subprocess.run([str(box.env.python), str(probe)], env=box.environ(), cwd=str(box.project), capture_output=True, timeout=60)
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    assert heavy(box.modules()) == sorted(HEAVY)
