"""A token and the account beside it are one thing: two commands at one time, an account put back from
an earlier sign-in, files somebody else could have written, and a place that does not let go."""

from __future__ import annotations

import fcntl
import json
import os
import subprocess
import sys
import time

import f3_support as s
import pytest
from f3_support import Box, StandIn
from poisson_contract_tests.cloud import says

FOLDER = "the folder ~/.poisson/cloud did not let the lab remove what is kept there"
PERHAPS = "the keychain may still hold its token"
ENDED = "Another sign-in was kept on this machine while this one waited, so this one was ended. Run poisson cloud to see the other."
CANNOT_READ = "The kept sign-in cannot be read. Run poisson login."
STAYS = f"Poisson Cloud did not confirm that the sign-in is ended, so it may stay valid there until {s.ENDS}. {s.END_IT}"


def live(cloud: StandIn) -> bool:
    return any(not token.ended for token in cloud.issued.values())


def in_front(box: Box, body: str) -> None:
    """A keychain whose first word is `body`, shell that may exit before the stand-in is asked."""
    front = box.harness / "front"
    front.write_text(f"#!/bin/sh\n{body}\nexec '{box.keychain.command}' \"$@\"\n", encoding="utf-8")
    front.chmod(0o755)
    box.security = str(front)


@pytest.fixture(params=["keychain", "files"])
def place(request: pytest.FixtureRequest, box: Box) -> str:
    if request.param == "files":
        box.no_keychain()
    return request.param


# --- two at one time --------------------------------------------------------------------------------


def while_waiting(box: Box, cloud: StandIn, does) -> None:  # noqa: ANN001
    """The first sign-in's poll is answered once `does` has been done, and with its tokens."""

    def answered(request, usual):  # noqa: ANN001, ANN202
        does()
        cloud.approve(next(iter(cloud.signins.values())).user_code)
        return usual()

    cloud.script("C26", answered)


@pytest.mark.parametrize("confirmed", [True, False], ids=["confirmed", "not confirmed"])
def test_f3_14_a_sign_in_that_finishes_second_is_ended_and_the_first_is_left(box: Box, cloud: StandIn, place: str, confirmed: bool) -> None:
    another = box.cloud()
    while_waiting(box, cloud, lambda: box.signed_in(another))
    if not confirmed:
        cloud.script("C27", says(503, "unavailable"))
    ran = box.run("login", at=cloud)
    not_kept = f"Another sign-in was kept on this machine while this one waited, so this one was not kept. {STAYS}"
    assert (ran.code, ran.lines[-1]) == (1, ENDED if confirmed else not_kept)
    assert live(cloud) is not confirmed and live(another)
    assert box.account()["address"] == another.address and box.token() in another.issued
    assert "until" in box.run("cloud").out and [one.token for one in another.requests if one.token] == [box.token()]


def test_f3_14_what_is_written_and_removed_waits_for_the_folder(box: Box, cloud: StandIn, place: str) -> None:
    """While another command holds the folder nothing of the pair is written, and nothing is removed."""
    box.cloud_folder.mkdir(parents=True, mode=0o700)
    held = os.open(box.cloud_folder, os.O_RDONLY)
    try:
        while_waiting(box, cloud, lambda: fcntl.flock(held, fcntl.LOCK_EX))
        child = box.start("login", at=cloud)
        with pytest.raises(subprocess.TimeoutExpired):
            child.wait(timeout=4)
        assert cloud.calls()[-1] == "C26" and live(cloud)
        box.nothing_kept()
        fcntl.flock(held, fcntl.LOCK_UN)
        assert child.wait(timeout=60) == 0
        child.communicate()
        fcntl.flock(held, fcntl.LOCK_EX)
        child = box.start("logout")
        with pytest.raises(subprocess.TimeoutExpired):
            child.wait(timeout=2)
        assert box.token() in cloud.issued and box.account_file.exists()
        fcntl.flock(held, fcntl.LOCK_UN)
        assert child.wait(timeout=60) == 0
        child.communicate()
    finally:
        os.close(held)
    box.nothing_kept()


def test_f3_14_the_folder_is_not_held_while_the_person_is_in_the_browser(box: Box, cloud: StandIn) -> None:
    box.cloud_folder.mkdir(parents=True, mode=0o700)
    free: list[bool] = []

    def tried() -> None:
        held = os.open(box.cloud_folder, os.O_RDONLY)
        try:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
            free.append(True)
        finally:
            os.close(held)

    while_waiting(box, cloud, tried)
    assert box.run("login", at=cloud).code == 0 and free == [True]


def test_f3_14_signing_out_leaves_a_sign_in_that_was_kept_since(box: Box, cloud: StandIn) -> None:
    another = box.cloud()
    box.signed_in(another)
    newer, its = box.account_file.read_bytes(), str(box.token())
    box.run("logout")
    box.signed_in(cloud)

    def replaced(request, usual):  # noqa: ANN001, ANN202
        beside = box.cloud_folder / "beside"
        beside.write_bytes(newer)
        beside.replace(box.account_file)
        box.keychain.plant(s.SERVICE, s.ACCOUNT, its)
        return usual()

    cloud.script("C27", replaced)
    ran = box.run("logout")
    assert ran.code == 0 and not live(cloud) and "The sign-in is ended" in ran.out
    assert box.account_file.read_bytes() == newer and box.token() == its


# --- a pair that is none ----------------------------------------------------------------------------


def put_back(box: Box, cloud: StandIn, another: StandIn, how: str) -> None:
    """This sign-in's token beside an account that is not its own."""
    box.signed_in(another)
    older = box.account_file.read_bytes()
    box.run("logout")
    box.signed_in(cloud)
    if how == "an earlier one":
        box.account_file.write_bytes(older)
    else:
        held = box.account()
        held["address"] = another.address
        box.account_file.write_text(json.dumps(held), encoding="utf-8")
    cloud.requests.clear()
    another.requests.clear()


@pytest.mark.parametrize("how", ["an earlier one", "its own, with another address"])
def test_f3_14_a_token_beside_another_sign_ins_account_is_sent_nowhere(box: Box, cloud: StandIn, place: str, how: str) -> None:
    another = box.cloud()
    put_back(box, cloud, another, how)
    ran = box.run("cloud")
    assert (ran.code, ran.lines) == (0, [CANNOT_READ]) and json.loads(box.run("cloud", "--json").out)["signed_in"] == "not_read"
    out = box.run("logout")
    assert (out.code, out.said) == (1, s.out_unread(None) + "\n")
    assert cloud.requests == [] and another.requests == []
    box.nothing_kept()


def test_f3_14_signing_in_over_such_a_pair_says_so_and_replaces_it(box: Box, cloud: StandIn, place: str) -> None:
    another = box.cloud()
    put_back(box, cloud, another, "an earlier one")
    ran = box.signed_in(another)
    assert ran.lines[0] == s.not_read(until=None) and box.token() in another.issued
    assert [one for one in [*cloud.requests, *another.requests] if one.token] == []


def test_the_account_does_not_give_its_token_away(box: Box, cloud: StandIn) -> None:
    box.signed_in(cloud)
    raw, token = box.account_file.read_text(encoding="utf-8"), str(box.token())
    assert not s.marked(raw) and len(box.account()["token_check"]) == 64
    assert not any(token[at : at + 12] in raw for at in range(len(token) - 11))


# --- files somebody else could have written ---------------------------------------------------------


@pytest.mark.parametrize("mode", [0o620, 0o602, 0o666])
@pytest.mark.parametrize("which", ["account", "token"])
def test_a_file_that_others_can_write_is_not_read(box: Box, cloud: StandIn, which: str, mode: int) -> None:
    box.no_keychain()
    box.signed_in(cloud)
    cloud.requests.clear()
    os.chmod(box.account_file if which == "account" else box.token_file, mode)
    assert CANNOT_READ in box.run("cloud").lines and cloud.requests == []


def test_a_file_that_others_can_only_read_is_read(box: Box, cloud: StandIn) -> None:
    box.no_keychain()
    box.signed_in(cloud)
    for file in (box.account_file, box.token_file):
        os.chmod(file, 0o644)
    assert "Robin Tester" in box.run("cloud").out


SOMEBODY = """
import os
from poisson_labs.cloud import _keep
mine = _keep.found()
os.geteuid = lambda: os.getuid() + 1
print(mine.account is not None and bool(mine.token), _keep.found().account, _keep.token("files") == "")
"""


def test_a_file_of_somebody_elses_is_not_read(box: Box, cloud: StandIn) -> None:
    box.no_keychain()
    box.signed_in(cloud)
    done = subprocess.run([sys.executable, "-c", SOMEBODY], env=box.environ(), cwd=box.project, capture_output=True, text=True, timeout=60)
    assert done.stdout.strip() == "True None True", done.stderr


# --- a place that does not let go -------------------------------------------------------------------


def test_a_copy_the_keychain_may_hold_beside_the_file_is_said_and_goes_with_the_sign_in(box: Box, cloud: StandIn) -> None:
    """It takes the token, and then answers nothing about it."""
    in_front(box, '[ "$1" = -i ] || exit 36')
    cloud.approve_next = "member"
    ran = box.run("login", at=cloud)
    assert ran.code == 0 and box.account()["kept"] == "files"
    assert f"Its token is kept {s.KEPT_IN_FILES}. It is not shown. The keychain may hold a copy of it, which the lab could not remove.\n" in ran.out
    out = box.run("logout")
    assert (out.code, out.said) == (1, f"Signed out of fixture-team. The sign-in is ended, but {PERHAPS}.\n")
    box.security = str(box.keychain.command)
    box.signed_in(cloud)
    assert box.run("logout").code == 0
    box.nothing_kept()


def test_a_keychain_that_took_nothing_is_not_said_to_hold_a_copy(box: Box, cloud: StandIn) -> None:
    box.keychain.refuse()
    assert "may hold" not in box.signed_in(cloud).out


@pytest.mark.parametrize("ctrl_c", [False, True], ids=["refused", "ctrl-c"])
def test_no_token_was_kept_is_said_only_where_none_is(box: Box, cloud: StandIn, ctrl_c: bool) -> None:
    """The keychain takes the token and lets nobody take it out; the account cannot be written, or Ctrl-C comes."""
    box.account_file.mkdir(parents=True)
    strike = "[ \"$1\" = find-generic-password ] && kill -INT $PPID; " if ctrl_c else ""
    in_front(box, strike + '[ "$1" = delete-generic-password ] && exit 36')
    if ctrl_c:
        box.account_file.rmdir()
    cloud.approve_next = "member"
    if ctrl_c:
        in_front(box, '[ "$1" = -i ] && { kill -INT $PPID; }\n[ "$1" = delete-generic-password ] && exit 36')
    ran = box.run("login", at=cloud)
    held = "The keychain did not let the lab remove its token"
    if ctrl_c:
        assert (ran.code, ran.lines[-1]) == (130, f"Stopped. {held}.")
    else:
        assert (ran.code, ran.lines[-1]) == (1, f"Signed in, but the token could not be kept on this machine, so the sign-in was ended. {held} and {FOLDER}.")
    assert box.keychain.items() != {} and not live(cloud), "the line is there because this is so"


HOLDS = {"F3_HOLDS_FILES": "on"}


@pytest.mark.parametrize("confirmed", [True, False], ids=["confirmed", "not confirmed"])
def test_signing_out_where_the_files_stay_says_so_and_the_status_agrees(box: Box, cloud: StandIn, place: str, confirmed: bool) -> None:
    box.signed_in(cloud)
    if not confirmed:
        cloud.script("C27", says(503, "unavailable"))
    kept = box.token()
    ran = box.run("logout", env=HOLDS)
    line = f"Signed out of fixture-team. The sign-in is ended, but {FOLDER}." if confirmed else f"Not signed out: {FOLDER}. {STAYS}"
    assert (ran.code, ran.said) == (1, line + "\n") and box.account_file.exists()
    status = json.loads(box.run("cloud", "--json").out)["signed_in"]
    if place == "files":
        assert box.token() == kept and status == ("ended" if confirmed else "yes")


def test_signing_out_of_what_cannot_be_read_where_the_files_stay_is_not_signed_out(box: Box, cloud: StandIn, place: str) -> None:
    box.signed_in(cloud)
    box.account_file.write_text("{", encoding="utf-8")
    ran = box.run("logout", env=HOLDS)
    assert (ran.code, ran.said) == (1, f"Not signed out: {FOLDER}. The token could not be read, so Poisson Cloud was not asked to end it, and it may "
                                       f"stay valid there. {s.END_IT}\n")
    assert box.run("cloud").lines == [CANNOT_READ]


def test_signing_in_over_files_that_stay_names_the_folder(box: Box, cloud: StandIn) -> None:
    box.signed_in(cloud)
    cloud.end_token(str(box.token()))
    cloud.refuse_next = "denied"
    assert box.run("login", at=cloud, env=HOLDS).lines[0] == f"Your earlier sign-in had ended. {FOLDER[0].upper()}{FOLDER[1:]}."
    box.account_file.write_text("{", encoding="utf-8")
    first = box.run("login", at=cloud, env=HOLDS).lines[0]
    assert first == f"The sign-in kept on this machine could not be read, and {FOLDER}. It may still be valid on Poisson Cloud. {s.END_IT}"


def test_signing_out_of_an_account_that_cannot_be_read_over_a_locked_keychain(box: Box, cloud: StandIn) -> None:
    box.signed_in(cloud)
    box.account_file.write_text("{", encoding="utf-8")
    box.keychain.refuse()
    ran = box.run("logout")
    assert ran.code == 1 and ran.said.startswith(f"Signed out on this machine, but {PERHAPS}. The token could not be read, so ") and "is removed" not in ran.said


def test_a_folder_that_was_made_read_only_is_put_right_and_the_files_go(box: Box, cloud: StandIn) -> None:
    box.no_keychain()
    box.signed_in(cloud)
    os.chmod(box.cloud_folder, 0o500)
    assert box.run("logout").code == 0
    box.nothing_kept()
    assert box.cloud_folder.stat().st_mode & 0o777 == 0o700


def test_the_keychain_is_not_blamed_for_the_folder(box: Box, cloud: StandIn) -> None:
    box.no_keychain()
    box.signed_in(cloud)
    before = time.monotonic()
    assert "keychain" not in box.run("logout", env=HOLDS).said and time.monotonic() - before < 60
