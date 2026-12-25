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


#: One command, that says when it has tried five times for a folder another holds, and then waits to
#: be told that it was let go.
TRIES = """
import os, sys, time
from poisson_labs.cloud import _clock
asks, let_go, *words = sys.argv[1:]
real, tries = _clock.sleep, []
def sleep(seconds):
    if seconds < 1:
        tries.append(seconds)
        if len(tries) == 5:
            open(asks, "w").close()
            while not os.path.exists(let_go):
                time.sleep(0.01)
    real(seconds)
_clock.sleep = sleep
from poisson_labs.cli import main
raise SystemExit(main(words))
"""


def held_until_it_tried(box: Box, held: int, word: str, meanwhile, at: StandIn | None = None) -> str:  # noqa: ANN001
    """What the command said, where the folder is let go only after it tried five times. `meanwhile`
    is done before that."""
    asks, let_go = box.harness / "asks", box.harness / "let-go"
    for file in (asks, let_go):
        file.unlink(missing_ok=True)
    env = box.environ({s.ADDRESS: at.address} if at is not None else None)
    child = subprocess.Popen([sys.executable, "-c", TRIES, str(asks), str(let_go), word], env=env, cwd=box.project, stdout=subprocess.PIPE)
    end = time.monotonic() + 60
    while not asks.exists():
        assert child.poll() is None and time.monotonic() < end, "it did not wait for the folder"
        time.sleep(0.01)
    meanwhile()
    fcntl.flock(held, fcntl.LOCK_UN)
    let_go.touch()
    out = child.communicate(timeout=60)[0].decode()
    assert child.returncode == 0, out
    return out


def test_f3_14_what_is_written_and_removed_waits_for_the_folder(box: Box, cloud: StandIn, place: str) -> None:
    """While another command holds the folder nothing of the pair is written, and nothing is removed."""
    box.cloud_folder.mkdir(parents=True, mode=0o700)
    held = os.open(box.cloud_folder, os.O_RDONLY)
    try:
        while_waiting(box, cloud, lambda: fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB))
        assert "Signed in as" in held_until_it_tried(box, held, "login", box.nothing_kept, cloud)
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        calls = len(cloud.requests)

        def untouched() -> None:
            assert box.token() in cloud.issued and box.account_file.exists() and len(cloud.requests) == calls

        assert "The sign-in is ended" in held_until_it_tried(box, held, "logout", untouched)
    finally:
        os.close(held)
    box.nothing_kept()


BUSY = "Another poisson command is using the sign-in kept on this machine. Nothing was changed. Try again when it has ended."


@pytest.mark.parametrize("ctrl_c", [False, True], ids=["a minute", "ctrl-c"])
@pytest.mark.parametrize("word", ["login", "logout"])
def test_a_folder_another_command_holds_is_waited_for_a_minute_and_ctrl_c_stops_it(box: Box, cloud: StandIn, word: str, ctrl_c: bool) -> None:
    box.signed_in(cloud)
    kept, calls, before = box.account_file.read_bytes(), len(cloud.requests), box.clock.passed
    held = os.open(box.cloud_folder, os.O_RDONLY)
    try:
        fcntl.flock(held, fcntl.LOCK_EX)
        ran = box.run(word, at=cloud, env={"F3_INTERRUPT": "3"} if ctrl_c else None)
    finally:
        os.close(held)
    assert (ran.code, ran.lines[-1]) == ((130, "Stopped. You are still signed in on this machine." if word == "login" else "Stopped. Nothing was changed.")
                                         if ctrl_c else (1, BUSY))
    assert ctrl_c or 60 <= box.clock.passed - before <= 61
    assert box.account_file.read_bytes() == kept and box.token() in cloud.issued and len(cloud.requests) == calls and live(cloud)


@pytest.mark.parametrize("ctrl_c", [False, True], ids=["a minute", "ctrl-c"])
def test_a_sign_in_that_cannot_have_the_folder_is_ended(box: Box, cloud: StandIn, ctrl_c: bool) -> None:
    box.cloud_folder.mkdir(parents=True, mode=0o700)
    held = os.open(box.cloud_folder, os.O_RDONLY)
    try:
        while_waiting(box, cloud, lambda: fcntl.flock(held, fcntl.LOCK_EX))
        ran = box.run("login", at=cloud, env={"F3_INTERRUPT": "3"} if ctrl_c else None)
    finally:
        os.close(held)
    not_kept = "Signed in, but the token could not be kept on this machine, so the sign-in was ended. No token was kept."
    assert (ran.code, ran.lines[-1]) == ((130, "Stopped. No token was kept.") if ctrl_c else (1, not_kept)) and not live(cloud)
    box.nothing_kept()


def test_the_status_does_not_wait_for_the_folder(box: Box, cloud: StandIn) -> None:
    box.signed_in(cloud)
    held, before = os.open(box.cloud_folder, os.O_RDONLY), box.clock.passed
    try:
        fcntl.flock(held, fcntl.LOCK_EX)
        assert "until" in box.run("cloud").out and box.clock.passed == before
    finally:
        os.close(held)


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


def test_f3_14_a_sign_in_made_while_another_command_signs_out_is_kept_after_it_and_whole(box: Box, cloud: StandIn, place: str) -> None:
    """Signing out holds the folder from its first look to its last removal."""
    another, free, second = box.cloud(), [], []
    box.signed_in(cloud)

    def meanwhile(request, usual):  # noqa: ANN001, ANN202
        held = os.open(box.cloud_folder, os.O_RDONLY)
        try:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
            free.append(True)
        except BlockingIOError:
            free.append(False)
        finally:
            os.close(held)
        return usual()

    cloud.script("C27", meanwhile)
    assert box.run("logout").code == 0 and free == [False] and not live(cloud)
    box.nothing_kept()
    second.append(box.signed_in(another))
    assert box.token() in another.issued and live(another) and "until" in box.run("cloud").out


def test_a_sign_in_whose_file_was_only_touched_is_the_same_and_is_removed(box: Box, cloud: StandIn, place: str) -> None:
    box.signed_in(cloud)

    def touched(request, usual):  # noqa: ANN001, ANN202
        os.utime(box.account_file, ns=(1, 1))
        return says(503, "unavailable")(request, usual)

    cloud.script("C27", touched)
    ran = box.run("logout")
    assert (ran.code, ran.said) == (1, f"Signed out on this machine: the token is removed. {STAYS}\n")
    box.nothing_kept()


#: Two sign-ins kept one after the other, where the system does not say of the account whether it is there.
NOT_SAID = """
import errno, os, sys
from poisson_labs.cloud import _keep
about = {"address": "http://127.0.0.1:9/api/v1", "team": "a", "by": {"id": "m", "name": None}, "expires_at": "2027-01-20T00:00:00Z", "signed_in_at": "x"}
first, second = sys.argv[1:]
where = _keep.keep(first, about)[0]
real = os.stat
def stat(path, *args, **more):
    if str(path).endswith("account.json"):
        raise OSError(errno.EIO, "not said")
    return real(path, *args, **more)
os.stat = stat
try:
    _keep.keep(second, about)
except _keep.NotKept as not_kept:
    print(not_kept.why, sorted(not_kept.left))
os.stat = real
print(_keep.token(where) == first and _keep.found().token == first)
"""


def test_a_sign_in_is_not_kept_where_the_folder_does_not_say_whether_another_is(box: Box, place: str) -> None:
    done = subprocess.run([sys.executable, "-c", NOT_SAID, f"pc_cli_{'1' * 32}", f"pc_cli_{'2' * 32}"], env=box.environ(), cwd=box.project,
                          capture_output=True, text=True, timeout=60)
    assert done.stdout == "refused []\nTrue\n", done.stdout + done.stderr[-400:]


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
    """It refuses the token, and says that it holds none."""
    in_front(box, '[ "$1" = -i ] && exit 36')
    assert "may hold" not in box.signed_in(cloud).out and box.account()["kept"] == "files"


def test_a_keychain_that_does_not_say_whether_it_holds_a_copy_is_said_to_perhaps(box: Box, cloud: StandIn) -> None:
    box.keychain.refuse()
    assert "The keychain may hold a copy of it, which the lab could not remove.\n" in box.signed_in(cloud).out


@pytest.mark.parametrize("ctrl_c", [False, True], ids=["alone", "with the command"])
def test_a_keychains_program_cut_off_after_it_took_the_token_is_said_to_perhaps_hold_it(box: Box, cloud: StandIn, ctrl_c: bool) -> None:
    also = "kill -INT $PPID; " if ctrl_c else ""
    in_front(box, f"[ \"$1\" = -i ] && {{ '{box.keychain.command}' \"$@\"; {also}kill -INT $$; }}\nexit 36")
    cloud.approve_next = "member"
    ran = box.run("login", at=cloud)
    assert box.keychain.items() != {}, "the line is there because this is so"
    if ctrl_c:
        assert (ran.code, ran.lines[-1]) == (130, f"Stopped. {PERHAPS[0].upper()}{PERHAPS[1:]}.") and not live(cloud)
    else:
        assert ran.code == 0 and "The keychain may hold a copy of it, which the lab could not remove.\n" in ran.out


@pytest.mark.parametrize("ctrl_c", [False, True], ids=["refused", "ctrl-c"])
def test_no_token_was_kept_is_said_only_where_none_is(box: Box, cloud: StandIn, ctrl_c: bool) -> None:
    """The keychain takes the token and lets nobody take it out; the account cannot be written, or Ctrl-C comes."""
    in_front(box, ('[ "$1" = -i ] && { kill -INT $PPID; }\n' if ctrl_c else "") + '[ "$1" = delete-generic-password ] && exit 36')
    cloud.approve_next = "member"
    steps = [event["path"] for event in box.run("login", at=cloud).of("cloud file")]
    box.keychain.store.unlink()
    box.account_file.unlink(missing_ok=True)
    cloud.approve_next = "member"
    writes = next((at for at, path in enumerate(steps, 1) if ".account.json." in path), 0)
    ran = box.run("login", at=cloud, env=None if ctrl_c else {"F3_REFUSES_FILE": str(writes)})
    held = "The keychain did not let the lab remove its token"
    if ctrl_c:
        assert (ran.code, ran.lines[-1]) == (130, f"Stopped. {held}.")
    else:
        assert (ran.code, ran.lines[-1]) == (1, f"Signed in, but the token could not be kept on this machine, so the sign-in was ended. {held}.")
    assert box.keychain.items() != {} and not any(not cloud.issued[text].ended for text in box.keychain.items().values()), "the line is there because this is so"


HOLDS = {"F3_HOLDS_FILES": "on"}


@pytest.mark.parametrize("confirmed", [True, False], ids=["confirmed", "not confirmed"])
def test_signing_out_where_the_files_stay_says_so_and_the_status_agrees(box: Box, cloud: StandIn, place: str, confirmed: bool) -> None:
    box.signed_in(cloud)
    if not confirmed:
        cloud.script("C27", says(503, "unavailable"))
    kept = box.token()
    ran = box.run("logout", env=HOLDS)
    # Where the token was in the keychain it is gone, and only the account stays.
    start = f"Not signed out: {FOLDER}." if place == "files" else f"Signed out on this machine, but {FOLDER}."
    line = f"Signed out of fixture-team. The sign-in is ended, but {FOLDER}." if confirmed else f"{start} {STAYS}"
    assert (ran.code, ran.said) == (1, line + "\n") and box.account_file.exists()
    status = json.loads(box.run("cloud", "--json").out)["signed_in"]
    if place == "files":
        assert box.token() == kept and status == ("ended" if confirmed else "yes")
    else:
        assert box.token() is None and status == "no"


@pytest.mark.parametrize("which", ["token.cli", "account.json"])
def test_the_account_stays_where_the_tokens_file_does_and_the_status_agrees(box: Box, cloud: StandIn, which: str) -> None:
    box.no_keychain()
    box.signed_in(cloud)
    cloud.script("C27", says(503, "unavailable"))
    ran = box.run("logout", env={"F3_HOLDS_FILES": which})
    token_stays = which == "token.cli"
    assert (ran.code, ran.said) == (1, f"{'Not signed out:' if token_stays else 'Signed out on this machine, but'} {FOLDER}. {STAYS}\n")
    assert box.account_file.exists() and box.token_file.exists() is token_stays
    assert json.loads(box.run("cloud", "--json").out)["signed_in"] == ("yes" if token_stays else "no")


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


@pytest.mark.parametrize("why", ["ended", "not read"])
def test_signing_in_over_files_that_stay_ends_there(box: Box, cloud: StandIn, why: str) -> None:
    """A folder that lets no file go would not take the new sign-in either: nobody is sent to the browser."""
    box.signed_in(cloud)
    if why == "ended":
        cloud.end_token(str(box.token()))
    else:
        box.account_file.write_text("{", encoding="utf-8")
    cloud.requests.clear()
    cloud.approve_next = "member"
    ran = box.run("login", at=cloud, env=HOLDS)
    assert ran.code == 1 and len(ran.lines) == 1 and FOLDER[1:] in ran.lines[0] and not {"C25", "C26"} & set(cloud.calls())
