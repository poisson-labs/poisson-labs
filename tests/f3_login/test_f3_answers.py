"""An answer counts only when it is the document it should be, and what is shown never holds a value
that is not for the screen."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys

import f3_support as s
import pytest
from f3_support import Box, StandIn
from poisson_contract_tests.cloud import broken, changed

WHO = "poisson.api.whoami/1"


@pytest.fixture
def kept(box: Box, cloud: StandIn) -> str:
    box.signed_in(cloud)
    cloud.requests.clear()
    return str(box.token())


# --- signing out ------------------------------------------------------------------------------------


@pytest.mark.parametrize("answer", [s.document(200, {"schema": "poisson.api.logout/1", "ended": False}), s.document(200, {"schema": "poisson.api.logout/1"}),
                                    s.document(200, {"schema": "poisson.api.logout/1", "ended": 1}), s.document(200, {"ended": True}),
                                    s.document(200, {"schema": "another/1", "ended": True}), s.document(200, []), broken(200)],
                         ids=["not ended", "no word", "a number", "no schema", "another", "a list", "no document"])
def test_f3_11_only_the_sign_outs_own_document_says_it_is_ended(box: Box, cloud: StandIn, kept: str, answer) -> None:  # noqa: ANN001
    cloud.script("C27", answer)
    ran = box.run("logout")
    assert ran.code == 1 and "The sign-in is ended" not in ran.out and f"did not confirm that the sign-in is ended, so it may stay valid there until {s.ENDS}." in ran.out
    box.nothing_kept()


# --- whether a sign-in holds ------------------------------------------------------------------------


def who(cloud: StandIn, **keys: object) -> dict:
    member = cloud.people["member"]
    return {"schema": WHO, "signed_in": True, "by": {"id": member.id, "name": member.name}, **keys}


@pytest.mark.parametrize("keys", [{"signed_in": False}, {"signed_in": 1}, {"schema": "another/1"}, {"by": {"id": "mem_another", "name": "Robin Tester"}}, {"by": None},
                                  {"by": {}}, {"team": "another-team"}], ids=str)
def test_f3_10_a_sign_in_holds_only_where_the_answer_says_so_of_this_member(box: Box, cloud: StandIn, kept: str, keys: dict) -> None:
    cloud.script("O3", *[s.document(200, who(cloud, **keys))] * 3)
    assert json.loads(box.run("cloud", "--json").out)["signed_in"] == "not_said"
    ran = box.run("login", at=cloud)
    assert ran.code == 1 and "did not say whether your sign-in still holds. You are still signed in on this machine." in ran.out
    assert "Already" not in ran.out and box.token() == kept


@pytest.mark.parametrize("keys", [{}, {"team": "fixture-team"}, {"something": "new"}], ids=str)
def test_f3_10_an_answer_that_names_no_team_is_as_good(box: Box, cloud: StandIn, kept: str, keys: dict) -> None:
    cloud.script("O3", *[s.document(200, who(cloud, **keys))] * 2)
    assert json.loads(box.run("cloud", "--json").out)["signed_in"] == "yes" and box.run("login", at=cloud).code == 0


# --- the tokens -------------------------------------------------------------------------------------


@pytest.mark.parametrize("schema", ["poisson.api.device_token/2", "another/1", None])
def test_f3_5_tokens_in_another_document_are_ended_and_not_kept(box: Box, cloud: StandIn, schema: str | None) -> None:
    cloud.approve_next = "member"
    cloud.script("C26", changed(schema=schema))
    ran = box.run("login", at=cloud)
    assert ran.code == 1 and "so the sign-in was ended. No token was kept." in ran.lines[-1]
    assert cloud.calls()[-1] == "C27" and all(token.ended for token in cloud.issued.values())
    box.nothing_kept()


@pytest.mark.parametrize("keys", [{"mcp_token": None}, {"mcp_token": ""}, {"mcp_token": 5}], ids=str)
def test_f3_5_the_other_token_is_not_needed(box: Box, cloud: StandIn, keys: dict) -> None:
    cloud.approve_next = "member"
    cloud.script("C26", changed(**keys))
    assert box.run("login", at=cloud).code == 0 and box.token() in cloud.issued


@pytest.mark.parametrize("life", [301, 600, 86400])
def test_f3_1_a_code_that_would_live_longer_than_five_minutes_stops_it(box: Box, cloud: StandIn, life: int) -> None:
    cloud.script("C25", changed(expires_in=life))
    ran = box.run("login", at=cloud)
    assert ran.code == 1 and "answered in a way this version of the lab does not read" in ran.lines[-1] and "C26" not in cloud.calls()


@pytest.mark.parametrize("prefix", ["pc_ses_", "pc_mcp_", "pc_poll_", "PC_CLI_", "another-form-"])
def test_f3_5_a_token_that_has_not_the_terminals_form_is_ended_and_not_kept(box: Box, cloud: StandIn, prefix: str) -> None:
    def another(request, usual):  # noqa: ANN001, ANN202
        given = usual()
        text = given.body["cli_token"]
        given.body["cli_token"] = prefix + text.removeprefix("pc_cli_")
        cloud.issued[given.body["cli_token"]] = cloud.issued.pop(text)
        return given

    cloud.approve_next = "member"
    cloud.script("C26", another)
    ran = box.run("login", at=cloud)
    assert ran.code == 1 and "so the sign-in was ended. No token was kept." in ran.lines[-1] and not s.marked(ran.said)
    assert cloud.received("C27")[0].token.startswith(prefix) and all(token.ended for token in cloud.issued.values())
    box.nothing_kept()


@pytest.mark.parametrize("keychain", [True, False], ids=["keychain", "files"])
def test_a_kept_token_that_has_not_the_terminals_form_is_not_sent(box: Box, cloud: StandIn, keychain: bool) -> None:
    if not keychain:
        box.no_keychain()
    box.signed_in(cloud)
    cloud.requests.clear()
    text, account = str(box.token()).replace("pc_cli_", "pc_mcp_"), box.account()
    account["token_check"] = hashlib.sha256(f"{account['address']}\n{text}".encode()).hexdigest()
    box.account_file.write_text(json.dumps(account), encoding="utf-8")          # a pair but for its form
    box.keychain.plant(s.SERVICE, s.ACCOUNT, text) if keychain else box.token_file.write_text(text, encoding="utf-8")
    assert "The kept sign-in cannot be read. Run poisson login." in box.run("cloud").lines and cloud.requests == []


def test_the_form_of_the_terminals_token_is_written_once() -> None:
    assert [str(file.relative_to(s.SRC)) for file in sorted(s.SRC.rglob("*.py")) for _ in range(file.read_text(encoding="utf-8").count("pc_cli_"))] \
        == ["cloud/_clean.py"]


# --- the code's life --------------------------------------------------------------------------------

SLOW_SCREEN = """
import sys
from poisson_labs.cloud import _clock, _commands
real = _commands.main
def main(word, rest, say):
    def slow(text):
        say(text)
        if "Waiting for you" in text:
            _clock.sleep(float(sys.argv[1]))
    return real(word, rest, slow)
_commands.main = main
from poisson_labs.cli import main
raise SystemExit(main(["login"]))
"""


@pytest.mark.parametrize(("seconds", "polls"), [(303, 0), (300, 0), (296, 1), (13, 58)])
def test_f3_3_no_poll_goes_out_after_the_codes_life_whatever_the_screen_took(box: Box, cloud: StandIn, seconds: int, polls: int) -> None:
    done = subprocess.run([sys.executable, "-c", SLOW_SCREEN, str(seconds)], env=box.environ({s.ADDRESS: cloud.address}), cwd=box.project, capture_output=True,
                          text=True, timeout=60)
    assert done.returncode == 1 and done.stdout.endswith("Sign-in ran out: the code was not approved in time. Run poisson login again.\n")
    asked = [(one.at - cloud.received("C25")[0].at).total_seconds() for one in cloud.received("C26")]
    assert (len(asked), all(at < 300 for at in asked)) == (polls, True), asked


def test_f3_3_the_codes_life_runs_from_before_it_was_asked_for(box: Box, cloud: StandIn) -> None:
    def late(request, usual):  # noqa: ANN001, ANN202
        given = usual()
        box.clock.advance(13)
        return given

    cloud.script("C25", late)
    assert box.run("login", at=cloud).code == 1
    assert (cloud.received("C26")[-1].at - cloud.received("C25")[0].at).total_seconds() < 300


# --- what is shown ----------------------------------------------------------------------------------


@pytest.mark.parametrize("where", ["the page", "the code"])
def test_a_page_or_a_code_that_holds_the_poll_value_is_not_shown(box: Box, cloud: StandIn, where: str) -> None:
    def echo(request, usual):  # noqa: ANN001, ANN202
        given = usual()
        if where == "the code":
            given.body["poll"] = given.body["user_code"]
        else:
            given.body["verification_uri"] = f"https://auth.poissonlabs.ai/{given.body['poll']}"
        return given

    cloud.script("C25", echo)
    ran = box.run("login", at=cloud)
    assert ran.code == 1 and "open " not in ran.out and not s.marked(ran.said) and "C26" not in cloud.calls()


@pytest.mark.parametrize("secret", ["cli_token", "mcp_token", "poll"])
@pytest.mark.parametrize("field", ["name", "id", "team"])
def test_a_name_a_member_or_a_team_that_holds_a_secret_stops_it_and_ends_it(box: Box, cloud: StandIn, field: str, secret: str) -> None:
    def echo(request, usual):  # noqa: ANN001, ANN202
        given = usual()
        value = f"x {request.json['poll'] if secret == 'poll' else given.body[secret]}"
        (given.body if field == "team" else given.body["by"])[field] = value
        return given

    cloud.approve_next = "member"
    cloud.script("C26", echo)
    ran = box.run("login", at=cloud)
    assert ran.code == 1 and "so the sign-in was ended. No token was kept." in ran.lines[-1] and not s.marked(ran.said)
    assert all(token.ended for token in cloud.issued.values())
    box.nothing_kept()


@pytest.mark.parametrize("page", ["https://auth.poissonlabs.ai:99999/device", "https://auth.poissonlabs.ai:65536", "http://127.0.0.1:65536/device",
                                  "https://auth.poissonlabs.ai:0/device", "http://localhost:99999/device", "https://[::1]:70000/device"])
def test_a_page_at_a_port_no_machine_has_is_not_shown(box: Box, cloud: StandIn, page: str) -> None:
    cloud.script("C25", changed(verification_uri=page))
    ran = box.run("login", at=cloud)
    assert ran.code == 1 and page not in ran.out and "C26" not in cloud.calls()


@pytest.mark.parametrize("page", ["https:///device", "https://", "https://?x", "https://:443/device", "https://[abc]/device", "https://[::::]/d", "https://-a/device",
                                  "https://me@auth.poissonlabs.ai/device"])
def test_a_page_that_names_no_host_is_not_shown(box: Box, cloud: StandIn, page: str) -> None:
    cloud.script("C25", changed(verification_uri=page))
    ran = box.run("login", at=cloud)
    assert ran.code == 1 and page not in ran.out and "C26" not in cloud.calls()


@pytest.mark.parametrize("page", ["https://auth.poissonlabs.ai/device", "https://[::1]:8443/device", "https://auth.poissonlabs.ai"])
def test_a_page_with_a_host_is_shown(box: Box, cloud: StandIn, page: str) -> None:
    cloud.approve_next = "member"
    cloud.script("C25", changed(verification_uri=page))
    assert f"  open   {page}\n" in box.run("login", at=cloud).out


@pytest.mark.parametrize("address", ["https://[abc]/api/v1", "https://[::::]/api/v1", "https://[1:2:3]/api/v1", "https://[.]/api/v1"])
def test_an_address_in_brackets_that_is_no_ipv6_address_is_refused(box: Box, address: str) -> None:
    ran = box.run("login", env={s.ADDRESS: address})
    assert ran.code == 2 and "not a cloud address" in ran.err and ran.reached == set()


# --- the folder and the switch ----------------------------------------------------------------------


def test_f3_30_with_no_sign_in_the_status_says_nothing_of_the_folder(box: Box, cloud: StandIn) -> None:
    box.system()
    assert box.run("cloud", at=cloud).lines == ["signed in       no. run poisson login"]
    assert json.loads(box.run("cloud", "--json", at=cloud).out)["system"] is None


@pytest.mark.parametrize("word", ["login", "logout", "cloud"])
def test_a_cloud_folder_that_cannot_be_read_leaves_the_commands_as_they_were(box: Box, word: str) -> None:
    without = box.run(word)
    box.cloud_folder.mkdir(parents=True)
    os.chmod(box.cloud_folder, 0)
    try:
        ran = box.run(word)
    finally:
        os.chmod(box.cloud_folder, 0o700)
    assert (ran.code, ran.said) == (without.code, without.said) and ran.code == 2


# --- an open chat ----------------------------------------------------------------------------------

CHAT = """
import os, sys
from pathlib import Path
from poisson_labs.chat._files import Files, KEY_NOT_KEPT
files = Files(Path(os.environ["XDG_STATE_HOME"]) / "poisson-labs", os.getcwd(), os.environ)
token, *ordinary = sys.argv[1:]
said = [files.holds_key(f"use {token} here"), files.holds_key(token[:20]), files.kept(token) == KEY_NOT_KEPT]
print(said, [line for line in ordinary if files.holds_key(line)])
"""
#: Lines a person types or reads, each with 20 and more characters in a row or with the first of a token's.
ORDINARY = ["explain reports/checkout-2026-12-23.json", "see https://example.com/a/page/of/some/length?at=2026-12-23T23:20:00Z", "abcdefghij0123456789",
            "0123456789abcdef0123456789abcdef01234567", "a token begins pc_cli_", "pc_cli_ and pc_cli_short", "why did it fail"]


@pytest.mark.parametrize("how", ["it opens", "it is locked", "the account is damaged", "the account is a list", "the folder does not say", "signed out"])
def test_a_chat_hides_what_has_the_form_of_a_token_and_no_ordinary_line_and_never_asks_the_keychain(box: Box, cloud: StandIn, kept: str, how: str) -> None:
    if how == "it is locked":
        box.keychain.refuse()
    elif how.startswith("the account"):
        box.account_file.write_text("{" if how == "the account is damaged" else "[]", encoding="utf-8")
    elif how == "the folder does not say":
        os.chmod(box.cloud_folder, 0)
    elif how == "signed out":
        box.run("logout")
    before = box.keychain.command_lines()
    try:
        done = subprocess.run([sys.executable, "-c", CHAT, kept, *ORDINARY], env=box.environ(), cwd=box.project, capture_output=True, text=True, timeout=60)
    finally:
        os.chmod(box.cloud_folder, 0o700)
    assert done.stdout.strip() == "[True, True, True] []", done.stdout + done.stderr[-400:]
    assert box.keychain.command_lines() == before


def test_a_question_with_a_path_in_it_is_kept_while_the_keychain_is_locked(box: Box, cloud: StandIn, kept: str) -> None:
    box.keychain.refuse()
    assert box.run(typed=f"{ORDINARY[0]}\nwhat is {kept}\n/exit\n").code == 0
    written = b"\n".join(raw for name, raw in box.files().items() if name.startswith("state")).decode()
    assert ORDINARY[0] in written and "[a line holding a key was not kept]" in written and kept not in written


# --- Ctrl-C and another thread ----------------------------------------------------------------------

ANOTHER_THREAD = """
import os, signal, threading, time
from poisson_labs.cloud import _ctrl_c
def another():
    with _ctrl_c.guarded():
        pass
with _ctrl_c.guarded():
    _ctrl_c.shut()
    one = threading.Thread(target=another)
    one.start()
    one.join()
    os.kill(os.getpid(), signal.SIGINT)
    time.sleep(0.2)
    print("noted", _ctrl_c.struck())
"""


def test_a_command_in_another_thread_does_not_open_the_door_to_ctrl_c(box: Box) -> None:
    done = subprocess.run([sys.executable, "-c", ANOTHER_THREAD], env=box.environ(), cwd=box.project, capture_output=True, text=True, timeout=60)
    assert done.stdout.strip() == "noted True", done.stdout + done.stderr[-400:]
