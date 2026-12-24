"""An answer counts only when it is the document it should be, and what is shown never holds a value
that is not for the screen."""

from __future__ import annotations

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

LOCKED = """
import os, sys
from pathlib import Path
from poisson_labs.chat._files import Files, KEY_NOT_KEPT
files = Files(Path(os.environ["XDG_STATE_HOME"]) / "poisson-labs", os.getcwd(), os.environ)
token, refuse, before = sys.argv[1:]
form = "use abcdefghij0123456789 here"
said = [files.holds_key(f"use {token} here"), files.holds_key(form), files.holds_key("why did it fail"), files.kept(form) == KEY_NOT_KEPT]
files.add_turn(form, [form] * 30)
asked = sum(1 for line in open(os.path.join(os.path.dirname(refuse), "argv.jsonl")) if "find-generic-password" in line)
os.unlink(refuse)
print(asked - int(before), said, [files.holds_key(f"use {token} here"), files.holds_key(form), files.holds_key("why did it fail")])
"""


def test_a_chat_hides_what_could_be_the_token_until_the_keychain_gives_it_and_then_the_token(box: Box, cloud: StandIn, kept: str) -> None:
    """And it asks once for each line typed, however long the answer is."""
    box.keychain.refuse()
    before = (box.keychain.folder / "argv.jsonl").read_text(encoding="utf-8").count("find-generic-password")
    done = subprocess.run([sys.executable, "-c", LOCKED, kept, str(box.keychain.folder / "refuse"), str(before)], env=box.environ(), cwd=box.project,
                          capture_output=True, text=True, timeout=60)
    assert done.stdout.strip() == "1 [True, True, False, True] [True, False, False]", done.stdout + done.stderr[-400:]


@pytest.mark.parametrize("damage", ["{", "[]"])
def test_a_chat_beside_an_account_it_cannot_read_hides_what_could_be_a_token(box: Box, cloud: StandIn, kept: str, damage: str) -> None:
    code = "import os\nfrom pathlib import Path\nfrom poisson_labs.chat._files import Files\n" \
           "f = Files(Path(os.environ['XDG_STATE_HOME']) / 'poisson-labs', os.getcwd(), os.environ)\nprint(f.holds_key('abcdefghij0123456789'), f.holds_key('a line'))"
    box.account_file.write_text(damage, encoding="utf-8")
    done = subprocess.run([sys.executable, "-c", code], env=box.environ(), cwd=box.project, capture_output=True, text=True, timeout=60)
    assert done.stdout.strip() == "True False", done.stderr[-400:]
