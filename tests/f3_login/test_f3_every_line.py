"""Ctrl-C at every line that signing in and signing out run, and a refusal at every step they take
with a file or with the keychain. After each, the last line said is what is so."""

from __future__ import annotations

import os
import shutil

import f3_support as s
import pytest
from f3_support import Box, Ran, StandIn
from poisson_contract_tests.cloud import says

SHARDS = 6
#: How many lines run at most before the command begins. Ctrl-C there changes nothing and says nothing.
BEGUN = {"login": 40, "logout": 14}
#: On, and Ctrl-C comes at each line each time it runs, and not only the first and the last time.
EVERY_TIME = os.environ.get("F3_EVERY_TIME") == "on"


def live(cloud: StandIn) -> bool:
    return any(not token.ended for token in cloud.issued.values())


def holds_true(box: Box, cloud: StandIn, ran: Ran, where: str) -> bool:
    """That what was said last is so. Whether anything was said at all."""
    word = where.partition(",")[0]
    held = {one for one in box.keychain.items().values()} | ({box.token_file.read_text().strip()} if box.token_file.is_file() else set())
    account, text, last = box.account_file.is_file(), ran.out, ran.lines[-1] if ran.lines else ""
    about = f"{where}: exit {ran.code}, said {last!r}; an account: {account}, tokens kept: {len(held)}, live: {live(cloud)}"
    assert "did not expect" not in ran.said and ran.err == "", about
    if "Signed in as" in text:
        assert account and live(cloud) and held <= set(cloud.issued) and held, about
        assert "may hold a copy" in text or len(box.keychain.items()) + box.token_file.is_file() == 1, about
    elif "Nothing was changed" in last or "still signed in" in last or not text:
        assert (account, len(held)) == ((True, 1) if live(cloud) else (False, 0)), about
    else:
        assert not live(cloud) or "may stay valid" in last or "may still be valid" in last, about
        assert not (account or held) or "did not let" in last or "may still hold" in last, about
    if word == "logout" and box.token_file.is_file() and "still valid" not in last:
        assert "Not signed out" in last or "is ended, but" in last or "Nothing was changed" in last or not text, about
    if "Not signed out" in last:
        assert account, about
    if held or account:
        assert "is removed" not in last and "No token was kept" not in last, about
    return bool(text)


def again(box: Box, cloud: StandIn, word: str) -> None:
    """The machine as it was: signed in for signing out, and not for signing in."""
    kept = (box.account_file, box.token_file, box.keychain.store)
    before = box.harness / "signed-in"
    if word == "logout" and before.is_dir():
        for file in kept:
            file.unlink(missing_ok=True)
            if (before / file.name).is_file():
                shutil.copy2(before / file.name, file)
        for token in cloud.issued.values():
            token.ended = False
        return
    for file in kept:
        file.unlink(missing_ok=True)
    cloud.issued.clear()
    cloud.signins.clear()
    if word == "login":
        cloud.approve_next = "member"
        return
    box.signed_in(cloud)
    before.mkdir()
    for file in kept:
        if file.is_file():
            shutil.copy2(file, before / file.name)


def lines_of(box: Box, cloud: StandIn, word: str, script) -> list[int]:  # noqa: ANN001
    """Where Ctrl-C comes, counted in lines run: the first and the last time that each line runs."""
    noted = box.harness / "lines"
    again(box, cloud, word)
    script()
    box.run(word, at=cloud, env={"F3_LINES": str(noted)})
    ran = noted.read_text(encoding="utf-8").split()
    first, last = {}, {}
    for at, line in enumerate(ran, 1):
        first.setdefault(line, at)
        last[line] = at
    return list(range(1, len(ran) + 1)) if EVERY_TIME else sorted({*first.values(), *last.values()})


@pytest.mark.parametrize("shard", range(SHARDS))
@pytest.mark.parametrize(("place", "word", "on"), [("keychain", "login", ""), ("keychain", "logout", ""), ("keychain", "logout, not confirmed", ""),
                                                   ("files", "login", ""), ("files", "logout", ""), ("files", "logout, not confirmed", ""),
                                                   ("keychain", "login", "+"), ("keychain", "logout", "+")])
def test_f3_9_ctrl_c_at_any_line_ends_with_a_true_line(box: Box, cloud: StandIn, place: str, word: str, on: str, shard: int) -> None:
    """Pressed once, or (`+`) held down from that line on."""
    if place == "files":
        box.no_keychain()
    word, _, unsure = word.partition(",")

    def script() -> None:
        if unsure:
            cloud.script("C27", says(503, "unavailable"))

    at = lines_of(box, cloud, word, script)
    assert len(at) > 150, "the lines were not seen"
    silent = []
    for line in at[shard::SHARDS]:
        again(box, cloud, word)
        script()
        ran = box.run(word, at=cloud, env={"F3_STRIKE": f"{line}{on}"})
        if not holds_true(box, cloud, ran, f"{word}, Ctrl-C at line {line}{on}"):
            silent.append(line)
    assert all(line <= BEGUN[word] for line in silent), silent


COUNTED = """
n=0; [ -f {count} ] && read n < {count}; n=$((n + 1)); echo $n > {count}
{when} && {{ {before}exit 36; }}
"""


@pytest.mark.parametrize("after", [False, True], ids=["once", "from then on"])
@pytest.mark.parametrize("does", [False, True], ids=["refused", "done, and not said"])
@pytest.mark.parametrize("word", ["login", "logout"])
def test_a_keychain_that_refuses_at_any_step_is_told_as_it_is(box: Box, cloud: StandIn, word: str, does: bool, after: bool) -> None:
    met, count, front = [], box.harness / "count", box.harness / "front"
    for step in range(1, 7):
        box.security = str(box.keychain.command)
        again(box, cloud, word)
        count.unlink(missing_ok=True)
        front.write_text("#!/bin/sh" + COUNTED.format(count=f"'{count}'", when=f"[ $n -{'ge' if after else 'eq'} {step} ]",
                                                      before=f"'{box.keychain.command}' \"$@\" > /dev/null 2>&1; " if does else "")
                         + f"exec '{box.keychain.command}' \"$@\"\n", encoding="utf-8")
        front.chmod(0o755)
        box.security = str(front)
        assert holds_true(box, cloud, box.run(word, at=cloud), f"{word}, the keychain at step {step}")
        met.append(int(count.read_text()) >= step)
    assert met[0] and not met[-1], "every step the command takes was tried, and one more"


@pytest.mark.parametrize("after", ["", "+"], ids=["once", "from then on"])
@pytest.mark.parametrize("word", ["login", "logout"])
@pytest.mark.parametrize("place", ["keychain", "files"])
def test_a_folder_that_refuses_at_any_step_is_told_as_it_is(box: Box, cloud: StandIn, place: str, word: str, after: str) -> None:
    if place == "files":
        box.no_keychain()
    again(box, cloud, word)
    steps = len(box.run(word, at=cloud).of("cloud file"))
    assert steps > 4
    for step in range(1, steps + 1):
        again(box, cloud, word)
        ran = box.run(word, at=cloud, env={"F3_REFUSES_FILE": f"{step}{after}"})
        assert holds_true(box, cloud, ran, f"{word}, the folder at step {step}{after}")
