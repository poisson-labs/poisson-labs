"""What the three commands say in the corners: a keychain that will not open, Ctrl-C over a sign-in
that is kept, a folder below a system's, and a chat that is open while the sign-in changes."""

from __future__ import annotations

import json
import re

import f3_support as s
import pytest
from f3_support import Box, StandIn
from poisson_contract_tests.cloud import MARK, changed, says

STUCK = "the keychain did not let the lab remove"


@pytest.fixture
def kept(box: Box, cloud: StandIn) -> str:
    box.signed_in(cloud)
    cloud.requests.clear()
    return str(box.token())


# --- a keychain that will not open ------------------------------------------------------------------


def test_a_locked_keychain_is_a_sign_in_that_cannot_be_read_and_not_none(box: Box, cloud: StandIn, kept: str) -> None:
    box.keychain.refuse()
    ran = box.run("cloud")
    assert ran.lines == [f"Poisson Cloud   {cloud.origin}", "The kept sign-in cannot be read. Run poisson login."]
    assert json.loads(box.run("cloud", "--json").out)["signed_in"] == "not_read" and cloud.requests == []


def test_signing_out_over_a_locked_keychain_does_not_say_the_token_is_removed(box: Box, cloud: StandIn, kept: str) -> None:
    box.keychain.refuse()
    ran = box.run("logout")
    assert ran.code == 1 and STUCK in ran.said and "is removed" not in ran.said and s.END_IT in ran.said
    assert box.keychain.items() == {(s.SERVICE, s.ACCOUNT): kept} and not box.account_file.exists() and cloud.requests == []


def test_signing_in_over_a_locked_keychain_does_not_say_the_old_token_is_removed(box: Box, cloud: StandIn, kept: str) -> None:
    box.keychain.refuse()
    cloud.approve_next = "member"
    ran = box.run("login", at=cloud)
    assert ran.code == 0 and STUCK in ran.lines[0] and "is removed" not in ran.lines[0] and s.ENDS in ran.lines[0]
    assert box.account()["kept"] == "files" and f"Its token is kept {s.KEPT_IN_FILES}." in ran.out


# --- Ctrl-C over a sign-in that is kept -------------------------------------------------------------


def test_ctrl_c_while_a_kept_sign_in_is_looked_up_does_not_say_no_token_is_kept(box: Box, cloud: StandIn, kept: str) -> None:
    import signal
    import time

    child: list = []

    def struck(request, usual):  # noqa: ANN001, ANN202
        child[0].send_signal(signal.SIGINT)
        time.sleep(1)
        return s.Answer(0, hang_up=True)

    cloud.script("O3", struck)
    child.append(box.start("login", at=cloud))
    out, _ = child[0].communicate(timeout=60)
    assert (child[0].returncode, out.decode()) == (130, "Stopped. You are still signed in on this machine.\n")
    assert box.token() == kept and cloud.calls() == ["O3"]


# --- the code and the page --------------------------------------------------------------------------


@pytest.mark.parametrize(("life", "said"), [(300, "5 minutes"), (119, "1 minute"), (60, "1 minute"), (45, "45 seconds"), (1, "1 second")])
def test_how_long_the_code_works_is_said_in_words(box: Box, cloud: StandIn, life: int, said: str) -> None:
    cloud.approve_next = "member"
    cloud.script("C25", changed(expires_in=life))
    assert f"The code works for {said}. Ctrl-C stops." in box.run("login", at=cloud).out


@pytest.mark.parametrize("keys", [{"expires_in": 0}, {"expires_in": 10**400}, {"expires_in": True}, {"interval": 0}, {"interval": -5}, {"interval": 5.5}],
                         ids=lambda keys: " ".join(f"{k}={str(v)[:8]}" for k, v in keys.items()))
def test_a_life_or_a_gap_that_is_no_count_of_seconds_stops_it_before_a_code_is_shown(box: Box, cloud: StandIn, keys: dict) -> None:
    cloud.script("C25", changed(**keys))
    ran = box.run("login", at=cloud)
    assert ran.code == 1 and "does not read (HTTP 200). No token was kept." in ran.said and "  type   " not in ran.said
    assert cloud.calls() == ["O2", "C25"]


def test_a_page_with_the_code_in_its_address_is_not_shown(box: Box, cloud: StandIn) -> None:
    cloud.script("C25", changed(user_code="RRGQ-BJVS", verification_uri="https://auth.poissonlabs.ai/device?code=RRGQ-BJVS"))
    ran = box.run("login", at=cloud)
    assert ran.code == 1 and "answered a sign-in page or code the lab does not show" in ran.said and "RRGQ" not in ran.said


def test_the_example_names_a_team_that_can_be_typed(box: Box, cloud: StandIn) -> None:
    cloud.script("C26", says(409, "refused", "team_required", teams=["Not A Slug", "globex"]))
    assert box.run("login", at=cloud).lines[-1] == ("You are in more than one team: ?, globex. Run poisson login --team globex, or name another.")


# --- `poisson cloud`'s folder, and its document -----------------------------------------------------


def test_a_folder_below_a_systems_is_that_systems(box: Box, cloud: StandIn, kept: str) -> None:
    box.system()
    here = box.run("cloud").out
    (box.project / ".git").mkdir(exist_ok=True)
    below = box.project / "src" / "deeper"
    below.mkdir(parents=True)
    whole = box.project
    box.project = below
    try:
        assert box.run("cloud").out == here and "this folder     cs-agents" in here
    finally:
        box.project = whole


def test_a_copy_of_a_systems_folder_is_no_system(box: Box, cloud: StandIn, kept: str) -> None:
    import shutil

    box.system()
    copy = box.project.parent / "copy"
    shutil.copytree(box.project, copy)
    whole = box.project
    box.project = copy
    try:
        assert "this folder" not in box.run("cloud").out
    finally:
        box.project = whole


def test_the_document_has_these_keys_and_these_words(box: Box, cloud: StandIn) -> None:
    none = {"schema": "poisson.lab.cloud_status/1", "signed_in": "no", "address": None, "team": None, "by": None, "until": None, "system": None}
    assert json.loads(box.run("cloud", "--json", at=cloud).out) == none
    box.system()
    box.signed_in(cloud)
    held = json.loads(box.run("cloud", "--json").out)
    assert held == {"schema": "poisson.lab.cloud_status/1", "signed_in": "yes", "address": cloud.origin, "team": "fixture-team", "by": "Robin Tester",
                    "until": s.ENDS, "system": {"id": "cs-agents-prod", "name": "cs-agents", "id_taken": True, "send": held["system"]["send"],
                               "answer": None, "last_sent": None, "last_try": None}}
    cloud.script("O3", says(503, "unavailable"))
    assert json.loads(box.run("cloud", "--json").out)["signed_in"] == "not_said"
    cloud.end_token(str(box.token()))
    assert json.loads(box.run("cloud", "--json").out)["signed_in"] == "ended"
    cloud._stop()
    assert json.loads(box.run("cloud", "--json").out)["signed_in"] == "not_reached"


# --- the help of each word --------------------------------------------------------------------------


@pytest.mark.parametrize("word", ["login", "logout", "cloud"])
def test_each_words_help_starts_with_its_usage_and_asks_nothing(box: Box, cloud: StandIn, word: str) -> None:
    ran = box.run(word, "--help", at=cloud)
    assert ran.code == 0 and ran.err == "" and ran.out.startswith(f"poisson {word}")
    assert cloud.requests == [] and ran.programs == [] and not box.cloud_folder.exists()


# --- the chat ---------------------------------------------------------------------------------------


def test_the_chat_never_asks_the_keychain_however_much_is_typed(box: Box, cloud: StandIn, kept: str) -> None:
    before = len(box.keychain.command_lines())
    ran = box.run(typed="one\ntwo\nthree\n/help\n/exit\n")
    asked = box.keychain.command_lines()[before:]
    assert ran.code == 0 and asked == []


def test_a_chat_with_no_sign_in_kept_never_starts_the_keychain(box: Box) -> None:
    assert box.run(typed="one\ntwo\n/exit\n").code == 0
    assert box.keychain.command_lines() == [] and not box.cloud_folder.exists()


SWAPPED = """
import os, sys
from pathlib import Path
from poisson_labs.chat._files import Files
from poisson_labs.cloud import _keep
files = Files(Path(os.environ["XDG_STATE_HOME"]) / "poisson-labs", os.getcwd(), os.environ)
first, second = sys.argv[1:]
about = {"address": "http://127.0.0.1:9/api/v1", "team": "a", "by": {"id": "m", "name": None}, "expires_at": "2027-01-20T00:00:00Z", "signed_in_at": "x"}
said = [files.holds_key(first)]
_keep.keep(first, about); said.append(files.holds_key(first))
_keep.remove(); said.append(files.holds_key(first))
_keep.keep(second, about); said += [files.holds_key(second), files.holds_key(first), files.holds_key("a line")]
print(said)
"""


def test_a_chat_that_is_open_while_the_sign_in_changes_hides_the_new_token_and_the_old(box: Box) -> None:
    import subprocess
    import sys

    done = subprocess.run([sys.executable, "-c", SWAPPED, f"pc_cli_{MARK}{'1' * 16}", f"pc_cli_{MARK}{'2' * 16}"], env=box.environ(), cwd=box.project,
                          capture_output=True, text=True, timeout=60)
    assert done.stdout.strip() == "[True, True, True, True, True, False]", done.stdout + re.sub(MARK, "...", done.stderr)
