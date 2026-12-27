"""`/cloud`: the chat reads this repo's send setting (O16) and, on a typed `/cloud send on` or
`/cloud send off`, writes it (O17) with the person's `by`, which carries no name on a team
container.

The chat runs in script mode in a box whose lab home points at a stand-in server on this
machine's loopback. The stand-in answers `/health`, O16 and O17 for the box's system, keeps every
request, and answers anything else 404. No test here reaches beyond loopback.

Those tests are of a machine that names no Poisson Cloud and holds no sign-in, where the chat sends
nothing. The last two are signed in, on a machine of the tests of signing in (`tests/f3_login`),
where the third line says whether this machine sends.
"""

from __future__ import annotations

import http.server
import json
import threading
from collections.abc import Iterator
from typing import Any

import pytest
from f4_support import Box, after_home, said

SYSTEM = "cs-agents"
SEND = f"/api/v1/systems/{SYSTEM}/send"
TOKEN = "a-made-up-token"
WHOSE = "this is this repo's setting, so it is your team's."
NOTHING_SENT = "this version sends nothing from this machine, whatever the setting reads."
TAKES = "that is not one of its forms: /cloud · /cloud send on · /cloud send off"


class Stand:
    """A stand-in local server: `/health`, and the send setting of one system."""

    def __init__(self, *, send: bool = False, answers_send: bool = True, team: str | None = None) -> None:
        self.document: dict[str, Any] = {"schema": "poisson.api.send/1", "send": send, "tool_names": "keyed", "key_env": "PARTNER_KEY"}
        self.seen: list[tuple[str, str, Any]] = []
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def _answer(self) -> None:
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b""
                body = json.loads(raw) if raw else None
                path = self.path.split("?", 1)[0]
                outer.seen.append((self.command, path, body))
                status, document = 404, {"error": "not_found", "reason": None, "sentence": "There is no such thing here."}
                if path == "/api/v1/health" and self.command == "GET":
                    status, document = 200, {"schema": "poisson.api.health/1", "ok": True, "started_at": "2026-01-01T00:00:00Z"}
                elif self.headers.get("Authorization") != f"Bearer {TOKEN}":
                    status, document = 401, {"error": "unauthorized", "reason": None, "sentence": "No token."}
                elif path == SEND and answers_send and self.command == "GET":
                    status, document = 200, dict(outer.document)
                elif path == SEND and answers_send and self.command == "PUT" and isinstance(body, dict):
                    outer.document.update(send=body["send"], tool_names=body["tool_names"], key_env=body.get("key_env"))
                    status, document = 200, dict(outer.document)
                data = json.dumps(document).encode("utf-8")
                self.send_response(status)
                if team is not None:
                    self.send_header("X-Poisson-Team", team)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = do_PUT = _answer

            def log_message(self, *args: Any) -> None:
                pass

        self.http = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.http.server_address[1]
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def writes(self) -> list[Any]:
        return [body for method, path, body in self.seen if method != "GET"]

    def close(self) -> None:
        self.http.shutdown()
        self.http.server_close()


@pytest.fixture
def stands(box: Box) -> Iterator[Any]:
    made: list[Stand] = []

    def make(**how: Any) -> Stand:
        stand = Stand(**how)
        made.append(stand)
        home = box.root / "lab-home"
        home.mkdir(exist_ok=True)
        (home / "service.address").write_text(f"http://127.0.0.1:{stand.port}/api/v1\n", encoding="utf-8")
        (home / "service.token").write_text(TOKEN + "\n", encoding="utf-8")
        (home / "install").write_text("a-made-up-install\n", encoding="utf-8")
        box.setup()
        return stand

    yield make
    for one in made:
        one.close()


def run(box: Box, *lines: str, **env: str | None) -> list[str]:
    ran = box.script(*lines, env={"F4_WORDS": None, "POISSON_LAB_HOME": str(box.root / "lab-home"), **env})
    assert ran.code == 0, ran.said
    # The word column's width is the chat's own; a line is compared with its spaces squeezed.
    return [" ".join(line.split()) for line in said(after_home(ran.out))]


def with_setting(box: Box, value: str) -> None:
    box.setup(box.project.joinpath("poisson.toml").read_text(encoding="utf-8") + f"\n[cloud]\nsend = {value}\n")


@pytest.mark.parametrize(("setting", "state"), [("true", "on"), ("false", "off")])
def test_cloud_reads_the_setting_in_its_three_lines_and_writes_nothing(box: Box, stands: Any, setting: str, state: str) -> None:
    stand = stands(send=setting == "true")
    with_setting(box, setting)
    lines = run(box, "/cloud")
    assert f"send [cloud] send is {state} in poisson.toml" in lines, lines
    at = lines.index(f"send [cloud] send is {state} in poisson.toml")
    assert lines[at + 1 : at + 3] == [WHOSE, NOTHING_SENT], lines
    assert stand.writes() == []


def test_cloud_with_no_setting_in_the_file_says_it_is_not_set(box: Box, stands: Any) -> None:
    stand = stands()
    lines = run(box, "/cloud")
    at = lines.index("send [cloud] send is not set in poisson.toml")
    assert lines[at + 1 : at + 3] == [WHOSE, NOTHING_SENT], lines
    assert stand.writes() == []


@pytest.mark.parametrize(("typed", "send", "state"), [("on", True, "on"), ("off", False, "off")])
def test_cloud_send_writes_the_setting_and_keeps_the_tool_names(box: Box, stands: Any, typed: str, send: bool, state: str) -> None:
    stand = stands(send=not send)
    lines = run(box, f"/cloud send {typed}", POISSON_TEAM=None)
    assert stand.writes() == [{"send": send, "tool_names": "keyed", "key_env": "PARTNER_KEY"}], stand.seen
    at = lines.index(f"ok [cloud] send is now {state} in poisson.toml")
    assert lines[at + 1 : at + 3] == [WHOSE, NOTHING_SENT], lines


def test_cloud_send_on_a_team_container_sends_by_with_no_name(box: Box, stands: Any) -> None:
    stand = stands()
    run(box, "/cloud send on", POISSON_TEAM="example-team", USER="ada", LOGNAME="ada", GIT_AUTHOR_NAME="Ada Lovelace")
    assert stand.writes() == [{"send": True, "tool_names": "keyed", "key_env": "PARTNER_KEY", "by": None}], stand.seen
    assert "ada" not in json.dumps(stand.writes()).lower()


def test_cloud_send_through_a_gate_sends_by_with_no_name(box: Box, stands: Any) -> None:
    stand = stands(team="example-team")
    run(box, "/cloud send off", POISSON_TEAM=None)
    assert stand.writes() == [{"send": False, "tool_names": "keyed", "key_env": "PARTNER_KEY", "by": None}], stand.seen


@pytest.mark.parametrize("typed", ["/cloud send", "/cloud send yes", "/cloud on", "/cloud send on now"])
def test_cloud_in_a_form_it_does_not_have_writes_nothing(box: Box, stands: Any, typed: str) -> None:
    stand = stands()
    lines = run(box, typed)
    assert TAKES in lines, lines
    assert stand.writes() == []


def test_cloud_is_listed_once_the_server_answers_its_read(box: Box, stands: Any) -> None:
    stands()
    lines = run(box, "/help")
    assert any(line.split()[:1] == ["/cloud"] or " /cloud " in f" {line} " for line in lines), lines
    assert any("the send setting, this repo's" in line for line in lines), lines


def test_cloud_is_not_listed_where_the_server_does_not_answer_its_read(box: Box, stands: Any) -> None:
    stand = stands(answers_send=False)
    lines = run(box, "/help", "/cloud send on")
    assert not any("the send setting, this repo's" in line for line in lines), lines
    assert 'no command "/cloud" in this version. type / for the commands.' in lines, lines
    assert stand.writes() == []


def test_the_send_setting_is_read_only_where_the_listing_is_read(box: Box, stands: Any) -> None:
    """The chat opens without reading O16: a command whose own calls are fixed asks nothing more."""
    stand = stands()
    run(box, "/exit")
    assert not [path for method, path, _ in stand.seen if path == SEND], "the send setting was read on opening"
    run(box, "/help")
    assert [path for method, path, _ in stand.seen if path == SEND and method == "GET"], "/help did not read the setting"


def test_no_line_of_cloud_says_results_are_sent(box: Box, stands: Any) -> None:
    stands()
    text = "\n".join(run(box, "/cloud", "/cloud send on", "/cloud", "/cloud send off")).lower()
    for said_ in ("results are sent", "will be sent", "results will", "is sent to", "are uploaded", "will upload"):
        assert said_ not in text, text


def test_a_model_may_name_the_bare_form_alone() -> None:
    from poisson_labs.chat import _text as text

    try:
        text.list_cloud(True)
        assert text.MAY_NAME["/cloud"] == ("/cloud",)
        assert "/cloud" in text.NAMES
        text.list_cloud(False)
        assert "/cloud" not in text.NAMES and "/cloud" not in text.MAY_NAME
    finally:
        text.list_cloud(False)


# --- signed in ------------------------------------------------------------------------------------


def typed(machine: Any, *lines: str) -> list[str]:
    ran = machine.run(typed="".join(f"{line}\n" for line in (*lines, "/exit")))
    assert ran.code == 0 and ran.refused == [], ran.said
    return [" ".join(line.split()) for line in ran.out.splitlines()]


def kept(machine: Any) -> dict[str, bytes]:
    """The project and what the lab keeps under the home. The chat's own history is beside them."""
    return {name: raw for name, raw in machine.files().items() if name.startswith("home/")}


def test_cloud_signed_in_keeps_its_first_two_lines_and_says_whether_this_machine_sends(signed_in_machine: Any) -> None:
    """Each time the third line is the state's own, and never that this version sends nothing."""
    machine, cloud = signed_in_machine, signed_in_machine.cloud()
    lab = machine.lab()
    machine.sends(cloud)
    before = kept(machine)
    said_of: dict[str, str] = {}

    def look(state: str, first: str) -> None:
        lines = typed(machine, "/cloud")
        at = lines.index(f"send [cloud] send is {first} in poisson.toml")
        assert lines[at + 1] == WHOSE and NOTHING_SENT not in lines, lines
        said_of[state] = lines[at + 2]

    look("all three", "on")
    assert kept(machine) == before and lab.asked("O17") == [] and cloud.received("C1") == [], "looking changed something"
    lab.set_send(False)
    look("the setting is off", "off")
    lab.set_send(True)
    assert machine.at_terminal("cloud", "send", "off").code == 0
    lab.set_send(True)
    look("no yes", "on")
    assert machine.run("logout").code == 0
    ran = machine.run(typed="/cloud\n/exit\n", at=cloud)
    assert "not signed in, so nothing is sent. run poisson login in a terminal." in ran.out
    assert said_of == {
        "all three": "this machine sends this repo's results to Poisson Cloud (team fixture-team).",
        "the setting is off": "nothing of this repo is sent from this machine: the setting is off.",
        "no yes": "nothing of this repo is sent from this machine: you have not said yes here. /cloud send on",
    }


@pytest.mark.parametrize("line", ["/cloud send", "/cloud send yes", "/cloud on", "/cloud send on now", "/cloud send now", "/cloud send earlier"])
def test_cloud_signed_in_has_the_same_three_forms(signed_in_machine: Any, line: str) -> None:
    machine, cloud = signed_in_machine, signed_in_machine.cloud()
    lab = machine.lab()
    machine.signed_in(cloud)
    cloud.requests.clear()
    before = kept(machine)
    assert TAKES in typed(machine, line)
    assert kept(machine) == before and lab.asked("O17") == [] and cloud.requests == []
