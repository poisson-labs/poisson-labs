"""The last moment before a request, and the first after it: what is read last, what Ctrl-C stops, what no Enter
ended, and an answer that was cut short. Each line says what is so by then, and names a command that does it."""

from __future__ import annotations

import fcntl
import json
import os
import pty
import select
import signal
import struct
import subprocess
import sys
import termios
import threading
import time
from collections.abc import Callable
from typing import Any

import f3_lab
import f3_lines as lines
import f3_support as s
import pytest
from f3_support import Box, StandIn, document
from poisson_contract_tests.cloud import Answer, Request
from test_f3_send_meanwhile import (
    ANOTHER_YES,
    CHANGED,
    NOT_IN_LOG,
    SLOW,
    killed,
    lost,
    names,
    no_file_over,
    not_known,
    send,
    slow_server,
    while_read,
    written_and_refused,
)

from poisson_labs.cloud import _ctrl_c

OTHER_NAMES = "not sent: how tool names are written was changed in poisson.toml meanwhile.\n"
OTHER_SYSTEM = ("This folder's system changed meanwhile, so your answer was not kept and nothing is sent. "
                "To turn sending on, run poisson cloud send on.\n")
NOTHING_MORE = "Nothing more of cs-agents is sent from this machine."
LEAVES = "press Ctrl-C again to leave"


@pytest.fixture
def lab(box: Box) -> f3_lab.LabStand:
    return box.lab()


def at_the_gate(lab: f3_lab.LabStand, does: Callable[[], Any]) -> None:
    """Something done in another terminal after the local server read the setting for the last time before a
    request, and before the command has its answer."""
    asked: list[bool] = []

    def answer(one: f3_lab.Seen, usual: Any) -> Any:
        asked.append(True)
        if len(asked) == 2:                 # the first is the command's own look at the three
            lab.lock.release()
            try:
                does()
            finally:
                lab.lock.acquire()
        return usual

    lab.instead["O16"] = answer


# --- what is read last ------------------------------------------------------------------------------------------------


def test_a_home_through_a_link_is_one_home(box: Box, cloud: StandIn) -> None:
    """`link/../lab` is the folder beside what the link leads to, and not the one beside the link."""
    theirs = f3_lab.LabStand(box)
    elsewhere = box.home / "elsewhere"
    (elsewhere / "inner").mkdir(parents=True)
    theirs.home.rename(elsewhere / "lab")
    theirs.home = elsewhere / "lab"
    box.holds(theirs)
    other = box.home / "work" / "other-copy"
    other.mkdir()
    (other / "poisson.toml").write_text(s.WITH_CAP + "\n[cloud]\nsend = true\n", encoding="utf-8")
    theirs.register(other)
    ours = box.lab()
    box.sends(cloud)
    ours.set_send(False)
    theirs.made(lines.RESULT)
    (box.home / ".poisson" / "link").symlink_to(elsewhere / "inner")
    home = f"{box.home}/.poisson/link/../lab"
    for word in ("now", "earlier", lines.RESULT):
        assert send(box, word, env={"POISSON_LAB_HOME": home}) == (1, lines.NO_SYSTEM)
    assert cloud.requests == []


def signs_out(box: Box, lab: f3_lab.LabStand) -> str:
    assert box.run("logout").code == 0
    return lines.missing("signed out")


def says_no(box: Box, lab: f3_lab.LabStand) -> str:
    assert box.at_terminal("cloud", "send", "off").out == lines.OFF
    return lines.missing("off")


def pulls_a_file_that_is_off(box: Box, lab: f3_lab.LabStand) -> str:
    lab.set_send(False)
    return lines.missing("off")


def keys_the_names(box: Box, lab: f3_lab.LabStand) -> str:
    file = box.project / "poisson.toml"
    text = file.read_text(encoding="utf-8")
    file.write_text(text.replace("[cloud]\n", '[cloud]\ntool_names = "keyed"\nkey_env = "DESK_KEY"\n'), encoding="utf-8")
    return OTHER_NAMES


@pytest.mark.parametrize("does", [signs_out, says_no, pulls_a_file_that_is_off, keys_the_names])
@pytest.mark.parametrize("how", ["now", "one", "earlier"])
def test_what_changed_while_the_setting_was_asked_for_the_last_time_stops_the_send(
        box: Box, cloud: StandIn, lab: f3_lab.LabStand, how: str, does: Callable[[Box, f3_lab.LabStand], str]) -> None:
    box.sends(cloud)
    lab.made("one", ended=-3600 if how == "earlier" else 0)
    line: list[str] = []
    at_the_gate(lab, lambda: line.append(does(box, lab)))
    assert send(box, how) == (1, line[0])
    assert cloud.received("C1") == cloud.received("C2") == [], "it went all the same"


@pytest.mark.parametrize("names_were", ["clear", "keyed"])
def test_names_are_written_as_the_file_said_when_the_record_was_made(box: Box, cloud: StandIn, lab: f3_lab.LabStand, names_were: str) -> None:
    box.sends(cloud)
    if names_were == "keyed":
        keys_the_names(box, lab)
    lab.made("one")
    file = box.project / "poisson.toml"
    before = file.read_text(encoding="utf-8")

    def changes() -> None:
        if names_were == "clear":
            keys_the_names(box, lab)
        else:                               # another key, and so other names
            file.write_text(before.replace("DESK_KEY", "OTHER_KEY"), encoding="utf-8")

    while_read(lab, changes)
    assert send(box, "now") == (1, OTHER_NAMES)
    assert cloud.received("C1") == [] and box.sent() == []
    file.write_text(before, encoding="utf-8")
    assert send(box, "now") == (0, lines.sent("one"))


# --- which yes it is -----------------------------------------------------------------------------------------------------


def test_a_yes_given_again_in_the_same_second_is_another_yes(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.signed_in(cloud)
    cloud.project("cs-agents-prod", "cs-agents", send=True)
    lab.made("one")

    def on() -> str:
        assert box.at_terminal("cloud", "send", "on", rest="n\n").code == 0
        return str(box.answers()[0]["at"])

    at = [on()]

    def again() -> None:
        assert send(box, "off")[0] == 0
        at.append(on())

    while_read(lab, again)
    assert send(box, "one") == (1, ANOTHER_YES)
    assert at[0] == at[1] and cloud.received("C1") == []


@pytest.mark.parametrize("typed", ["y\n", "n\n"])
def test_an_offer_that_waits_answers_for_the_yes_it_was_made_under(box: Box, cloud: StandIn, lab: f3_lab.LabStand, typed: str) -> None:
    box.sends(cloud)
    lab.made("one", ended=-3600)
    lab.made("ahead", ended=7200, send=False)           # it ends later than now, so both answers count from its end

    def answer(shown: str) -> str:
        assert send(box, "off")[0] == 0
        cloud.script("C2", document(503, {}))           # so nothing is offered after this one
        assert box.at_terminal("cloud", "send", "on").code == 0
        noted.append(box.answers()[0])
        return typed

    noted: list[dict[str, Any]] = []
    assert box.at_terminal("cloud", "send", "on", rest="\x04").code == 0
    code, said = send(box, "earlier", answer)
    assert cloud.received("C1") == [] and box.answers() == noted, "the newer yes has the older one's answer to the offer"
    if typed == "y\n":
        assert code == 1 and said.endswith("[y/N] " + ANOTHER_YES), said


# --- turning on over an older yes -------------------------------------------------------------------------------------------


def waits_with_the_setting_off(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    lab.made(lines.RESULT)
    box.clock.advance(5)
    lab.set_send(False)


def test_turning_on_that_was_refused_half_way_leaves_no_older_yes(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    waits_with_the_setting_off(box, cloud, lab)
    written_and_refused(lab)
    assert send(box, "on") == (1, f"A file could not be written.\n{NOTHING_MORE} [cloud] send is on in poisson.toml.\n")
    assert send(box, "now") == (1, lines.missing("no yes")) and cloud.received("C1") == []


def test_turning_on_that_was_cut_off_leaves_no_older_yes(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    waits_with_the_setting_off(box, cloud, lab)
    killed(box, lab)
    assert send(box, "on")[0] < 0
    del lab.instead["O17"]
    lab.set_send(True)
    assert send(box, "now") == (1, lines.missing("no yes")) and cloud.received("C1") == []


def test_a_yes_that_could_not_be_put_over_an_older_one_is_said_so(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    waits_with_the_setting_off(box, cloud, lab)

    def answer(asked: f3_lab.Seen, usual: Any) -> Any:
        lab.set_send(True)
        box.answers_file.unlink()
        (box.answers_file / "in the way").mkdir(parents=True)
        return 200, lab.send_setting()

    lab.instead["O17"] = answer
    assert send(box, "on") == (1, "[cloud] send is on in poisson.toml.\nThis machine's answer could not be written to ~/.poisson/cloud. "
                                  f"{NOTHING_MORE}\n")


# --- what a question's answer counts for -------------------------------------------------------------------------------------------


@pytest.mark.parametrize("typed", ["y\n", "n\n"])
def test_an_answer_does_not_count_once_the_sign_in_has_ended(box: Box, cloud: StandIn, lab: f3_lab.LabStand, typed: str) -> None:
    box.signed_in(cloud)
    cloud.project("cs-agents-prod", "cs-agents", send=True)

    def answer(shown: str) -> str:
        assert box.at_terminal("cloud", "send", "on").code == 0
        box.clock.advance(5)
        lab.made(lines.RESULT)
        cloud.end_token(str(box.token()))
        assert send(box, "now") == (1, lines.SIGNED_OUT)
        assert send(box, "off")[0] == 0
        lab.seen.clear()
        before.extend(box.answers())
        return typed

    before: list[dict[str, Any]] = []
    said = box.chat(answer).out
    assert lines.QUESTION + " " + CHANGED in said, said
    assert box.answers() == before and {one["send"] for one in before} == {"no"}
    assert lab.asked("O17") == [] and lab.send_setting()["send"] is False


def another_id(box: Box, lab: f3_lab.LabStand) -> None:
    file = box.project / "poisson.toml"
    file.write_text(file.read_text(encoding="utf-8").replace("cs-agents-prod", "cs-agents-next"), encoding="utf-8")


def another_name(box: Box, lab: f3_lab.LabStand) -> None:
    pointer = lab.home / "systems" / "cs-agents.json"
    pointer.rename(pointer.with_name("another.json"))


def no_system(box: Box, lab: f3_lab.LabStand) -> None:
    (lab.home / "systems" / "cs-agents.json").unlink()


@pytest.mark.parametrize("typed", ["y\n", "n\n"])
@pytest.mark.parametrize("where", ["login", "chat"])
@pytest.mark.parametrize("change", [another_id, another_name, no_system])
def test_an_answer_counts_for_the_system_the_question_named(box: Box, cloud: StandIn, lab: f3_lab.LabStand, where: str, typed: str,
                                                           change: Callable[[Box, f3_lab.LabStand], None]) -> None:
    def answer(shown: str) -> str:
        change(box, lab)
        return typed

    if where == "login":
        cloud.approve_next = "member"
        said = box.at_terminal("login", at=cloud, typed=[answer]).out
    else:
        box.signed_in(cloud)
        said = box.chat(answer).out
    assert lines.QUESTION + " " + OTHER_SYSTEM in said, said
    assert box.answers() == [] and lab.asked("O17") == [] and lab.send_setting()["send"] is False


@pytest.mark.parametrize("typed", ["y\n", "n\n", "\x04"], ids=["yes", "no", "left"])
def test_nothing_is_sent_in_the_turn_that_said_so(box: Box, cloud: StandIn, lab: f3_lab.LabStand, typed: str) -> None:
    """Another terminal turned sending on, signed in again and made a result while the question waited."""
    box.signed_in(cloud)
    cloud.project("cs-agents-prod", "cs-agents", send=True)

    def answer(shown: str) -> str:
        assert box.at_terminal("cloud", "send", "on").code == 0
        assert box.run("logout").code == 0
        box.signed_in(cloud)
        box.clock.advance(5)
        lab.made(lines.RESULT)
        return typed

    said = box.chat(answer).out
    assert (CHANGED in said) is (typed != "\x04") and "sent      " not in said, said
    assert cloud.received("C1") == []
    # The yes that was given there stands, and the next time the chat is opened it sends.
    assert lines.sent() in box.chat().out and names(cloud) == [lines.RESULT]


# --- what no Enter ended ----------------------------------------------------------------------------------------------------------------


def test_a_command_with_no_enter_after_it_is_not_run_by_the_plain_chat(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.signed_in(cloud)
    assert send(box, "off")[0] == 0
    lab.seen.clear()
    ran = box.at_terminal(env={"TERM": "dumb"}, typed=["/cloud send on" + s.END + s.END])
    assert ran.code == 0 and lines.ON not in ran.out, ran.out
    assert [one["send"] for one in box.answers()] == ["no"] and lab.asked("O17") == [] and lab.send_setting()["send"] is False


# --- an answer that was cut short ---------------------------------------------------------------------------------------------------------


def cut_short(request: Request, usual: Callable[[], Answer]) -> Answer:
    """The first bytes of the usual answer, and then the connection closed: its length still says how much was to come."""
    given = usual()
    whole = given.raw()
    return Answer(given.status, whole[:28], {"Connection": "close"}, f"application/json\r\nContent-Length: {len(whole)}")


def test_a_receipt_that_was_cut_short_is_a_lost_answer(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    lab.made(lines.RESULT)
    cloud.script("C1", cut_short)
    assert send(box, "now") == (1, not_known())
    assert [(one["outcome"], one["reason"]) for one in box.sent()] == [("waiting", "no_answer")]
    assert send(box, "now") == (0, lines.sent()) and len(cloud.records()) == 1


def test_a_401_that_was_cut_short_ends_the_sign_in(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    lab.made(lines.RESULT)
    cloud.end_token(str(box.token()))
    cloud.script("C1", cut_short)
    assert send(box, "now") == (1, lines.SIGNED_OUT)
    assert box.account()["cli_ended_at"] is not None


@pytest.mark.parametrize(("status", "said"), [(status, f"ANSWER {status}") for status in (307, 401, 403, 413, 429, 500, 503)]
                         + [(status, "SENT") for status in (200, 201, 400, 404, 409)])
@pytest.mark.parametrize("how", ["stalls", "closes"])
def test_a_status_is_an_answer_where_it_decides_alone(box: Box, status: int, said: str, how: str) -> None:
    head = f"HTTP/1.1 {status} Said\r\nContent-Type: application/json\r\nContent-Length: 200\r\n\r\n".encode() + b'{"schema": '
    with slow_server(head, b"x" * 100 if how == "stalls" else b"", 0.05) as (address, _):
        done = subprocess.run([sys.executable, "-c", SLOW, address], env=box.environ(), cwd=box.project, capture_output=True, text=True, timeout=60)
    assert done.stdout.split("\n")[0] == said, done.stdout + done.stderr


# --- Ctrl-C ----------------------------------------------------------------------------------------------------------------------------------


def typed_at(box: Box, *args: str, term: str, then: Callable[[Callable[[bytes], None], Callable[[], str]], None]) -> tuple[int, str]:
    """A command at a terminal whose keys `then` types when it likes, given what types and what was shown so far."""
    ours, theirs = pty.openpty()
    fcntl.ioctl(theirs, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 110, 0, 0))
    child = subprocess.Popen([sys.executable, s.CALL, *args], cwd=box.project, env=box.environ({"TERM": term}), stdin=theirs, stdout=theirs,  # noqa: S603
                             stderr=theirs, start_new_session=True, preexec_fn=s.take_terminal)
    raw, ends = bytearray(), time.monotonic() + 60
    threading.Thread(target=then, args=(lambda keys: os.write(ours, keys), lambda: raw.decode("utf-8", "replace")), daemon=True).start()
    try:
        more = b""
        while (more or child.poll() is None) and time.monotonic() < ends:
            try:
                more = os.read(ours, 65536) if select.select([ours], [], [], 0.1)[0] else b""
            except OSError:             # Linux's word for a terminal with nobody at its other end
                more = b""
            raw += more
        assert child.poll() is not None, raw.decode("utf-8", "replace")
    finally:
        if child.poll() is None:
            child.kill()
        child.wait()
        os.close(theirs)
        os.close(ours)
    return child.returncode, raw.decode("utf-8", "replace")


TERM = {"drawn": "xterm-256color", "plain": "dumb", "typed": "dumb"}


class Pressed:
    """Ctrl-C, pressed while a call waits for its answer, and what is typed when the chat is back at its prompt."""

    def __init__(self, how: str, *before: str) -> None:
        self.how, self.before, self.at = how, before, threading.Event()
        self.keys: Callable[[bytes], None] = lambda keys: None

    def press(self, keys: bytes = b"\x03") -> None:
        self.keys(keys)
        time.sleep(0.5)
        self.at.set()

    def __call__(self, typed: Callable[[bytes], None], shown: Callable[[], str]) -> None:
        self.keys = typed
        enter = b"\r" if self.how == "drawn" else b"\n"
        for line in self.before:
            self._prompt(shown)
            typed(line.encode() + enter)
        if self.how != "typed" and self.at.wait(30):
            time.sleep(1.5)
            typed(b"/exit" + enter)

    @staticmethod
    def _prompt(shown: Callable[[], str]) -> None:
        ends = time.monotonic() + 30
        while "›" not in shown() and time.monotonic() < ends:
            time.sleep(0.05)
        time.sleep(0.5)


def run_pressed(box: Box, pressed: Pressed) -> tuple[int, str]:
    return typed_at(box, *(["cloud", "send", "now"] if pressed.how == "typed" else []), term=TERM[pressed.how], then=pressed)


@pytest.mark.parametrize("how", ["drawn", "plain", "typed"])
@pytest.mark.parametrize("call", ["O25", "O43", "O16"])
def test_ctrl_c_before_the_request_lets_nothing_leave(box: Box, cloud: StandIn, lab: f3_lab.LabStand, how: str, call: str) -> None:
    """While the results are listed, while the first is read, and while the setting is read for the last time."""
    box.sends(cloud)
    lab.made("one")
    pressed = Pressed(how)
    at_the_gate(lab, pressed.press) if call == "O16" else while_read(lab, pressed.press, call)
    code, said = run_pressed(box, pressed)
    assert cloud.received("C1") == [] and box.sent() == [], said
    assert code == (130 if how == "typed" else 0) and LEAVES not in said, said
    assert send(box, "now") == (0, lines.sent("one"))


def test_ctrl_c_while_the_results_are_listed_is_used_up_also_where_none_waits(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    pressed = Pressed("drawn")
    while_read(lab, pressed.press, "O25")
    code, said = run_pressed(box, pressed)
    assert code == 0 and LEAVES not in said, said


def test_ctrl_c_is_what_ended_it_also_where_the_setting_went_off_meanwhile(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    lab.made("one")
    pressed = Pressed("typed")

    def both() -> None:
        lab.set_send(False)
        pressed.press()

    at_the_gate(lab, both)
    code, said = run_pressed(box, pressed)
    assert code == 130 and cloud.received("C1") == [], said


@pytest.mark.parametrize("how", ["drawn", "plain"])
def test_ctrl_c_while_a_send_fails_is_used_up_by_it(box: Box, cloud: StandIn, lab: f3_lab.LabStand, how: str) -> None:
    box.sends(cloud)
    lab.made("one")
    pressed = Pressed(how)

    def refuses(request: Request, usual: Callable[[], Answer]) -> Answer:
        pressed.press()
        return Answer(503, {"error": "unavailable", "reason": None, "sentence": "Not now.", "next": None})

    cloud.script("C1", refuses)
    code, said = run_pressed(box, pressed)
    assert code == 0 and "Poisson Cloud is not available right now." in said and LEAVES not in said, said
    assert [one["reason"] for one in box.sent()] == ["unavailable"]


def test_a_ctrl_c_that_was_noted_counts_no_longer_than_the_pass_it_came_in() -> None:
    """In a chat another pass follows, after the next run."""
    before = signal.signal(signal.SIGINT, signal.default_int_handler)
    try:
        with _ctrl_c.guarded():
            _ctrl_c.shut()
            signal.raise_signal(signal.SIGINT)
            assert _ctrl_c.struck()
        assert not _ctrl_c.struck()
        with _ctrl_c.guarded():
            assert not _ctrl_c.struck()
    finally:
        signal.signal(signal.SIGINT, before)


@pytest.mark.parametrize("how", ["drawn", "plain"])
def test_ctrl_c_stops_before_the_next_batch_of_ids_and_answers_no_offer(box: Box, cloud: StandIn, lab: f3_lab.LabStand, how: str) -> None:
    box.signed_in(cloud)
    cloud.project("cs-agents-prod", "cs-agents", send=True)
    assert send(box, "off")[0] == 0
    for at in range(1001):
        lab.made(f"result-{at:04}", ended=-7200 + at)
    pressed = Pressed(how, "/cloud send on")

    def slow(request: Request, usual: Callable[[], Answer]) -> Answer:
        pressed.press()
        return usual()

    cloud.script("C2", slow)
    code, said = run_pressed(box, pressed)
    assert [len(one.json["ids"]) for one in cloud.received("C2")] == [1000], said
    assert code == 0 and "This machine holds" not in said and LEAVES not in said, said
    assert [(one["send"], one["earlier"]) for one in box.answers()] == [("yes", None)]


def test_a_ctrl_c_during_the_last_batch_of_ids_does_not_answer_the_offer(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.signed_in(cloud)
    cloud.project("cs-agents-prod", "cs-agents", send=True)
    assert send(box, "off")[0] == 0
    lab.made("one", ended=-7200)
    pressed = Pressed("drawn", "/cloud send on")

    def slow(request: Request, usual: Callable[[], Answer]) -> Answer:
        pressed.press()
        return usual()

    cloud.script("C2", slow)
    code, said = run_pressed(box, pressed)
    assert code == 0 and "This machine holds" not in said and LEAVES not in said, said
    assert [(one["send"], one["earlier"]) for one in box.answers()] == [("yes", None)]


def test_a_line_that_enter_ended_is_kept_through_a_ctrl_c(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    for at, name in enumerate(("one", "two")):
        lab.made(name, ended=at)
    pressed = Pressed("drawn")

    def slow(request: Request, usual: Callable[[], Answer]) -> Answer:
        given = usual()
        pressed.press(b"/cloud send off\r/cloud send o\x03")
        return given

    cloud.script("C1", slow)
    code, said = run_pressed(box, pressed)
    assert code == 0 and names(cloud) == ["one"], said
    assert [one.body["send"] for one in lab.asked("O17")] == [False] and [one["send"] for one in box.answers()] == ["no"]


# --- what a line says is so ------------------------------------------------------------------------------------------------------------------------


def test_a_lost_answer_that_is_not_in_the_log_is_said_so(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    lab.made(lines.RESULT)
    size = 4 << 20                      # more than any other file a command writes here
    box.log_file.write_bytes(b"x" * (size - 1) + b"\n")
    box.log_file.chmod(0o600)
    lost(cloud)
    with no_file_over(size):
        assert send(box, "now") == (1, not_known() + NOT_IN_LOG)


def last_try(box: Box) -> str:
    return next(line for line in box.run("cloud").out.splitlines() if line.startswith("  last try"))


def test_poisson_cloud_names_the_command_that_tries_an_earlier_result_again(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    lab.made(lines.RESULT, ended=-3600)
    lost(cloud)
    assert send(box, "earlier", "y\n") == (1, "\n" + lines.offer(1, typed=True) + " " + not_known(again=False) + lines.count(0, 1))
    assert send(box, "now") == (0, lines.NONE_WAITS), "a pass takes nothing that ended before the yes"
    assert last_try(box) == f"  last try      not known (no_answer), 2026-12-28 12:00 UTC. poisson cloud send {lines.RESULT} tries it again."
    assert send(box, lines.RESULT) == (0, lines.sent())


def test_with_no_local_server_it_names_the_result(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    """Whether a pass would take it, the local server's list of jobs says. By its name it is tried either way."""
    box.sends(cloud)
    lab.made(lines.RESULT)
    lost(cloud)
    assert send(box, "now")[0] == 1
    assert last_try(box).endswith("poisson cloud send now says why.")
    (lab.home / "service.address").unlink()
    assert last_try(box).endswith(f"poisson cloud send {lines.RESULT} tries it again.")


def test_a_refusal_is_not_said_as_not_known_whatever_its_word(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    lab.made(lines.RESULT)
    cloud.script("C1", document(409, {"error": "refused", "reason": "no_answer", "sentence": "This one is not taken.", "next": None}))
    assert send(box, "now") == (1, lines.refused("This one is not taken."))
    assert last_try(box) == f"  last try      not sent (no_answer), 2026-12-28 12:00 UTC. poisson cloud send {lines.RESULT} tries it again."


def test_a_question_about_ids_that_had_left_is_not_said_as_not_reached(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    lab.made(lines.RESULT, ended=-3600)
    cloud.script("C2", s.carried_out_and_lost())
    assert send(box, "earlier") == (1, lines.unavailable(again=False))
    cloud._stop()
    assert send(box, "earlier") == (1, lines.unreachable(again=False))


def test_an_answer_with_nothing_of_its_own_to_tell_it_by_still_holds(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    """An answer that was written with no word for which one it is stands as it is, and so does what is sent on it."""
    box.sends(cloud)
    held = json.loads(box.answers_file.read_text(encoding="utf-8"))
    held["answers"] = [{key: one[key] for key in ("address", "team", "folder", "folder_id", "system_id", "send", "at", "earlier")} for one in held["answers"]]
    box.answers_file.write_text(json.dumps(held), encoding="utf-8")
    lab.made(lines.RESULT)
    assert send(box, "now") == (0, lines.sent())
