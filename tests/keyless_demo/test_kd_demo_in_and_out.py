"""Getting into the demo and out of it, and what its fixed sentences claim.

Held here, each on a run of `poisson demo` at a terminal:

- Another program on the port the server usually takes does not stop the demo: it starts its
  server on a free port and says so. The demo has no flag for a port, and a person who ran it
  with nothing installed has no `poisson up --port` to type.
- The address printed when no browser was opened is the page the next link of `poisson up`
  lands on, and neither the screen nor the kept record of it holds a one-time code.
- The line that names `/stats` names the folder it works from, and `/stats` answers there.
- The closing says what a repeat does: run again in place it shows the result and runs nothing;
  a fresh run needs the folder deleted, and the conversations go with it.
- The claim about the comparison: the two versions were recorded separately, one request can
  end differently by chance, and the result is what changed across the tries. A request left out
  is one whose recorded conversations used nothing the edit touches; nothing says the edit
  cannot reach it, and nothing says every difference comes from the edit.
- The screen is no longer than it was: 120 lines at 92 columns on the real recording.
- `poisson look` on the demo's folder says "1 file", puts one value on a line, and speaks to
  the person reading.
"""

from __future__ import annotations

import json
import re
import socket
import subprocess
import sys
import urllib.parse
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

import kd_demo as kd
import kd_support as s

stages = kd.make_fixture()

#: The longest the whole screen was before these sentences changed, with `--no-open`.
LINES_BEFORE = 120


def lab_command(stage: Any, *args: str, cwd: Path, typed: str | None = None, seconds: float = 180.0) -> str:
    """One command of the lab run in the stage's own environment, with what it printed."""
    done = subprocess.run([sys.executable, "-m", "poisson_labs", *args], cwd=str(cwd), env=stage.env(netoff=False), input=typed,
                          capture_output=True, text=True, timeout=seconds)
    return done.stdout + done.stderr


def jobs_of(stage: Any) -> list[str]:
    return sorted(job["name"] for job in stage.items("/jobs"))


@pytest.fixture(scope="module")
def ran(tmp_path_factory: pytest.TempPathFactory, story_demo: Any) -> Iterator[Any]:
    """`poisson demo --no-open` run once on the story fixture demo, its server left up."""
    if not kd.lk.built():
        pytest.fail("the lab's modules are not there")
    stage = kd.Stage(tmp_path_factory.mktemp("in-and-out"), story_demo, prove="real")
    code, shown = stage.run("--no-open")
    assert code == 0, shown.text[-3000:]
    stage.first = shown
    yield stage
    stage.close()


# ---------------------------------------------------------------- a port that is taken

def test_another_program_on_the_usual_port_does_not_stop_the_demo(stages: Any, story_demo: Any) -> None:
    """With another program listening on the port the server would take, the demo runs all six
    steps on a free port, says which and why before step 1, and the address it prints answers.
    Nothing tells the person to run `poisson up --port`."""
    stage = stages(story_demo)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as other:
        other.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        other.bind(("127.0.0.1", stage.port))
        other.listen(1)
        code, shown = stage.run("--no-open")
    assert code == 0 and sorted(shown.steps) == [1, 2, 3, 4, 5, 6], shown.text[-2500:]
    address, port, _, _ = shown.address()
    assert port != stage.port, "the demo says it serves on the port another program holds"
    said = " ".join(" ".join(shown.opening).split())
    assert f"Port {stage.port} is in use by another program on this machine, so the dashboard is on port {port} this time." in said, said
    assert "poisson up --port" not in shown.text and "Nothing was written" not in shown.text
    stage.port = port                                   # the server this run left up, for the stage to stop
    status, _ = stage.page(address)
    assert status == 200


def test_with_the_usual_port_free_nothing_is_said_of_ports(ran: Any) -> None:
    assert "is in use by another program" not in ran.first.text
    assert ran.first.address()[1] == ran.port


# ---------------------------------------------------------------- the address that was printed

def test_the_next_link_of_poisson_up_lands_on_the_page_the_demo_printed(ran: Any) -> None:
    """No browser was opened, so the demo asked the server for its page as a browser with no
    session does. The next one-time link that names no page lands on the change the closing
    named. The screen and the record kept of it hold no code."""
    address, port, system, number = ran.first.address()
    status, made = ran.ask("POST", "/session/code")
    assert status == 201 and urllib.parse.urlsplit(made["url"]).path == "/", made
    import http.client

    link = urllib.parse.urlsplit(made["url"])
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    try:
        connection.request("GET", f"{link.path}?{link.query}", headers={"Host": f"localhost:{port}"})
        reply = connection.getresponse()
        reply.read()
    finally:
        connection.close()
    assert reply.status == 302 and reply.getheader("Location") == f"/{system}/changes/{number}", (reply.status, reply.getheader("Location"))
    assert reply.getheader("Set-Cookie"), "the link opened no session"
    kept = (ran.folder() / ".poisson" / "lab" / "demo-screen.json").read_text(encoding="utf-8")
    for text in (ran.first.text, kept):
        assert "code=" not in text and made["code"] not in text
    assert "`poisson up` prints a link to it." in " ".join(" ".join(ran.first.closing).split())


# ---------------------------------------------------------------- /stats, from the folder it works in

def test_the_stats_line_names_the_folder_and_stats_answers_there(ran: Any) -> None:
    """Step 6's last line names the folder to run `poisson` from, and `/stats` typed there
    answers with the comparison's figures. Typed in the folder the demo was run from, the chat
    has no such command: that is why the line names the folder."""
    system = ran.first.address()[2]
    assert kd.HOW_SURE_IS_AT + f"./{system}." in ran.first.flat(6), ran.first.step(6)
    there = lab_command(ran, cwd=ran.folder(), typed="/stats\n")
    assert "test " in there and "runs " in there and "no command" not in there, there[-1500:]
    here = lab_command(ran, cwd=ran.cwd, typed="/stats\n")
    assert "test " not in here or "no command" in here, here[-800:]


# ---------------------------------------------------------------- what a repeat does

def test_the_closing_says_what_a_repeat_keeps_and_what_a_fresh_run_discards(ran: Any) -> None:
    system = ran.first.address()[2]
    closing = " ".join(" ".join(ran.first.closing).split())
    assert "`poisson demo` shows this result and runs nothing." in closing, closing
    assert f"For a fresh run, delete ./{system} first: its conversations go with it and the counts come out the same." in closing, closing
    assert not re.search(rf"delete ./{system} and run", closing)


def test_run_again_in_place_it_shows_the_result_and_starts_nothing(ran: Any) -> None:
    """What the closing promised of a repeat: the same result, and no new job."""
    before = jobs_of(ran)
    code, again = ran.run("--no-open")
    assert code == 0 and sorted(again.steps) == [6], again.text[-2000:]
    assert jobs_of(ran) == before
    assert again.address()[3] == ran.first.address()[3]


# ---------------------------------------------------------------- what the comparison shows

def test_the_screen_claims_what_changed_across_the_tries_and_no_more(ran: Any) -> None:
    """Step 5 says the two versions were recorded separately, that the same request can end
    differently by chance, and that this is why each is played many times. No line says the
    edit is the only difference, that any difference comes from the edit, or that the customers
    are the same on both sides."""
    five = ran.first.flat(5)
    assert "The two versions were recorded separately, so the same request can end differently by chance." in five, five
    assert re.search(r"That is why each is played (\d+|many) times: the result is what changed across them\.", five), five
    whole = ran.first.flat()
    for claim in ("only difference", "any difference", "comes from the edit", "same simulated customers", "Same customer, same"):
        assert claim not in whole, claim


def test_a_request_left_out_is_one_no_recorded_conversation_used_and_never_one_the_edit_cannot_reach(real_ran: Any) -> None:
    """On the real recording, whose comparison leaves a request out: step 5 counts the requests
    that run, names the one left out, and gives the reason the plan has for it."""
    shown, stage = real_ran.ok().shown, real_ran.stage
    plan = next(p for p in stage.items(f"/systems/{kd.q(shown.address()[2])}/plans") if p["kind"] == "compare")
    left = [one["scenario"] for one in plan["leaves_out"]]
    assert left and all(one["outcome"] == "not_seen" for one in plan["leaves_out"]), plan["leaves_out"]
    five = shown.flat(5)
    assert f"{len(plan['covers'])} of the {len(plan['covers']) + len(left)} requests run." in five, five
    for name in left:
        assert name in five
    assert re.search(r"(is|are) skipped: none of (its|their) recorded conversations used what the edit touches\.", five), five
    assert "cannot reach" not in shown.flat() and "could be touched" not in shown.flat()


def test_the_opening_names_the_fork_and_promises_what_the_steps_give(ran: Any) -> None:
    """The opening says the sample is a fork, and says the files, the edit and the conversations
    stay to be checked. It does not say every step ends with a line to run: three do."""
    opening = " ".join(" ".join(ran.first.opening).split())
    assert "a fork of OpenAI's open source \"Customer Service Agents Demo\"" in opening, opening
    assert "The files, the edit and the conversations stay here for you to check." in opening
    assert "Each ends with a line you can run" not in opening
    assert sum(1 for line in ran.first.lines if line.strip().startswith("Look:")) == 3


def test_step_2_says_what_decides_a_conversation(ran: Any) -> None:
    """Rules on what the agent did decide most conversations, an error or the turn limit the
    rest: the screen does not say a rule decides every one."""
    two = ran.first.flat(2)
    assert "Actions, errors and turn limits decide. No model grades." in two, two
    assert "A rule decides every conversation" not in two


# ---------------------------------------------------------------- the real recording's screen

def test_the_real_recordings_screen_is_no_longer_than_it_was(stages: Any) -> None:
    """At 92 columns, with `--no-open`, the whole screen of the real recording is at most the
    120 lines it was before, and no line is wider than the column."""
    import kd_wheel

    found = kd_wheel.real(None)
    assert found is not None, kd_wheel.NO_REAL_DEMO
    stage = stages(None if kd_wheel.real_is_installed() else found, prove="real")
    code, shown = stage.run("--no-open", seconds=300)
    assert code == 0, shown.text[-2500:]
    lines = shown.lines
    while lines and not lines[-1].strip():
        lines = lines[:-1]
    while lines and not lines[0].strip():
        lines = lines[1:]
    assert len(lines) <= LINES_BEFORE, f"the screen is {len(lines)} lines"
    assert max(len(line) for line in lines) <= 92


# ---------------------------------------------------------------- poisson look on the demo's folder

def test_the_look_on_the_demos_folder_speaks_to_the_person_reading(ran: Any) -> None:
    """`poisson look` in the demo's folder, whose one edit is uncommitted: "1 file edited"; each
    part the change reaches on a line of its own; the plan's sentence about uncommitted changes
    addressed to the reader; and one line saying the answer is about the look's copy and its
    proposed setup file, so "no run has been recorded" is not read as being about the folder."""
    said = lab_command(ran, "look", cwd=ran.folder(), seconds=240)
    assert "Your last change: 1 file edited since the last commit." in said, said[-3000:]
    assert "1 files" not in said
    assert not re.search(r"· \w+ \w+:", said), "two values share a line"
    assert "Tell the person" not in said and "plan.says" not in said
    assert s.lab("poisson_labs.look").OF_THE_COPY in " ".join(said.split())
    kinds = r"(?:tool|agent|service|model|scenario):"
    assert not [line for line in said.splitlines() if len(re.findall(kinds, line)) > 1], "a line holds two parts"


def test_the_kept_record_of_the_screen_is_what_was_printed(ran: Any) -> None:
    """The record kept beside the demo holds the lines the run printed: the new sentences are in
    it as printed, so an export made from it says what the screen said."""
    kept = json.loads((ran.folder() / ".poisson" / "lab" / "demo-screen.json").read_text(encoding="utf-8"))
    printed = [line.rstrip() for line in ran.first.lines if line.strip()]
    held = [line.rstrip() for line in kept["lines"] if line.strip()]
    assert held == printed[:len(held)] or held == printed, "the kept record is not the screen"
