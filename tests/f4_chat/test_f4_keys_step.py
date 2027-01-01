"""The first run's keys step (`setup 2 of 3 · keys`) asks for each missing key at a hidden
question and keeps what is typed in the macOS keychain.

- Each key found missing is asked for at a question that shows nothing typed. What is typed is
  kept in the keychain as a generic password whose service is the key variable's own name and
  whose account is `poisson-labs`, and the step says it was stored, without the value.
- Enter (and Esc, Ctrl-C or Ctrl-D) skips that key and says it was skipped. A write the keychain
  refuses is said, without the value.
- A key found in the shell, the folder's `.env`, the keys folder or the keychain is never asked
  for. With every key found, nothing is asked.
- With no keychain on the machine (no `security` command), the step says where to set a key and
  asks nothing.
- The typed value is in no output, no file the chat or the server writes, no log, no transcript,
  no recall line, no command line of any process and no answer of the local server; the
  keychain alone holds it. After the step the local server's key report names the key as found
  in the keychain.

The keychain is a stand-in (`f4_keychain`) that keeps its items in the test's own folder.
"""

from __future__ import annotations

import os
import pty
import re
import select
import subprocess
import time
from pathlib import Path
from typing import Any

import pytest
from f4_keychain import Keychain, install
from f4_support import KEY, KEYS_HEADER, REPO_HEADER, Box, Ran, Terminal, _drain, _take_terminal, squeeze

OPENAI, ANTHROPIC = "OPENAI_API_KEY", "ANTHROPIC_API_KEY"
NAMES = (OPENAI, ANTHROPIC)
#: The planted key a test types. Its hex form is how it travels to the keychain.
MARKER = "sk-" + "proj-KSMARKERtyped7Qw2Zr9Lb4Xv"
OTHER_MARKER = "sk-" + "ant-api03-KSMARKERtyped8Pn3Hd5Jc"
ACCOUNT = "poisson-labs"
USE_THE_DEMO = "1 Use the demo repo"


def asked(name: str) -> re.Pattern[str]:
    """The hidden question for one key: the variable's name, and that nothing typed is shown."""
    return re.compile(rf"(?m)^\s*{name}\b[^\n]*\bhidden\b")


def stored(name: str) -> str:
    return f"{name} stored in the keychain."


def skipped(name: str) -> str:
    return f"{name} skipped."


def forms(value: str) -> tuple[str, ...]:
    """The planted value as typed and as it is carried to the keychain."""
    return value, value.encode("utf-8").hex()


def keychain(box: Box) -> Keychain:
    return install(box.bin, box.harness / "keychain")


def to_the_keys(box: Box, **how: Any) -> Terminal:
    """Open the chat for the first time on a terminal and answer the model step no."""
    term = box.terminal(**how)
    term.wait_for("[y/N]")
    term.quiet()
    term.submit("n")
    term.wait_for(KEYS_HEADER)
    return term


def answer(term: Terminal, name: str, typed: str | None, *, keys: tuple[str, ...] = ("enter",)) -> None:
    """At `name`'s hidden question: type `typed`, then the keys (Enter by default)."""
    term.wait_for(lambda screen: asked(name).search("\n".join(screen.logical())) is not None)
    term.quiet()
    if typed:
        term.type(typed)
    for key in keys:
        term.key(key)
    term.quiet()


def files_holding(root: Path, values: tuple[str, ...], *, but: tuple[Path, ...] = ()) -> list[str]:
    """Every file under `root` that holds any of the values, except those named."""
    found = []
    left_out = {path.resolve() for path in but}
    for path in root.rglob("*"):
        if not path.is_file() or path.is_symlink() or path.resolve() in left_out:
            continue
        try:
            data = path.read_bytes()
        except OSError:
            continue
        if any(value.encode("utf-8") in data for value in values):
            found.append(str(path.relative_to(root)))
    return found


# --- asked, stored, said ------------------------------------------------------------------------


def test_ks_each_missing_key_is_asked_at_a_hidden_question_and_stored_under_its_own_name(new: Box) -> None:
    chain = keychain(new)
    with to_the_keys(new) as term:
        answer(term, OPENAI, MARKER)
        answer(term, ANTHROPIC, None)
        term.wait_for(USE_THE_DEMO)
        term.home()
        text = term.text()
        assert chain.items() == {OPENAI: {"account": ACCOUNT, "value": MARKER}}, "the key is not kept under its own name"
        assert stored(OPENAI) in text and skipped(ANTHROPIC) in text, text
        assert text.index(KEYS_HEADER) < text.index(stored(OPENAI)) < text.index(skipped(ANTHROPIC)) < text.index(REPO_HEADER), text
        for value in forms(MARKER):
            assert value.encode("utf-8") not in term.raw, "what was typed reached the terminal"
        term.leave()


def test_ks_at_plain_lines_the_terminal_does_not_echo_what_is_typed(new: Box) -> None:
    chain = keychain(new)
    ran, echoed = plain_with_echo(new, ("[y/N]", "n"), (f"{OPENAI} (hidden", MARKER), (f"{ANTHROPIC} (hidden", ""))
    assert chain.items() == {OPENAI: {"account": ACCOUNT, "value": MARKER}}, (ran.out, ran.said)
    assert asked(OPENAI).search(ran.out) and asked(ANTHROPIC).search(ran.out), ran.out
    assert stored(OPENAI) in ran.out and skipped(ANTHROPIC) in ran.out, ran.out
    for value in forms(MARKER):
        assert value not in ran.out and value not in ran.said, "what was typed was printed"
        assert value.encode("utf-8") not in echoed, "the terminal echoed what was typed"


@pytest.mark.parametrize("keys", [("enter",), ("esc",), ("ctrl-c",), ("ctrl-d",)], ids=["Enter", "Esc", "Ctrl-C", "Ctrl-D"])
def test_ks_enter_and_the_keys_that_answer_no_skip_a_key_and_say_so(new: Box, keys: tuple[str, ...]) -> None:
    chain = keychain(new)
    with to_the_keys(new) as term:
        answer(term, OPENAI, None, keys=keys)
        answer(term, ANTHROPIC, None, keys=keys)
        term.wait_for(USE_THE_DEMO)
        term.home()
        assert skipped(OPENAI) in term.text() and skipped(ANTHROPIC) in term.text(), term.text()
        assert chain.items() == {}, "a skipped key was stored"
        assert not any(line[:1] == ["-i"] for line in chain.command_lines()), "something was written for a skipped key"
        term.leave()


def test_ks_a_command_typed_at_the_first_runs_question_is_not_kept_and_the_question_stays(new: Box) -> None:
    chain = keychain(new)
    with to_the_keys(new) as term:
        answer(term, OPENAI, "/downstream")
        answer(term, OPENAI, MARKER)
        answer(term, ANTHROPIC, None)
        term.wait_for(USE_THE_DEMO)
        term.home()
        assert chain.items() == {OPENAI: {"account": ACCOUNT, "value": MARKER}}, term.text()
        term.leave()


def test_ks_a_part_typed_then_esc_stores_nothing(new: Box) -> None:
    """Esc after a part of a key is typed skips it: the part typed is kept nowhere."""
    chain = keychain(new)
    with to_the_keys(new) as term:
        answer(term, OPENAI, MARKER[:12], keys=("esc",))
        answer(term, ANTHROPIC, None)
        term.wait_for(USE_THE_DEMO)
        term.home()
        assert chain.items() == {} and skipped(OPENAI) in term.text(), term.text()
        term.leave()


def test_ks_a_write_the_keychain_refuses_is_said_without_the_value(new: Box) -> None:
    chain = keychain(new)
    chain.refuse()
    with to_the_keys(new) as term:
        answer(term, OPENAI, MARKER)
        answer(term, ANTHROPIC, None)
        term.wait_for(USE_THE_DEMO)
        term.home()
        text = term.text()
        assert stored(OPENAI) not in text and re.search(rf"{OPENAI} was not stored", text), text
        assert chain.items() == {}
        for value in forms(MARKER):
            assert value.encode("utf-8") not in term.raw
        term.leave()


# --- found keys are not asked for -----------------------------------------------------------------


@pytest.mark.parametrize("where", ["shell", "env_file", "keychain"])
def test_ks_a_key_found_is_never_asked_for(new: Box, where: str) -> None:
    chain = keychain(new)
    env: dict[str, str | None] = {}
    if where == "shell":
        env[OPENAI] = OTHER_MARKER
    elif where == "env_file":
        new.file(".env", f"{OPENAI}={OTHER_MARKER}\n")
    else:
        chain.plant(OPENAI, OTHER_MARKER)
    with to_the_keys(new, env=env) as term:
        answer(term, ANTHROPIC, None)
        term.wait_for(USE_THE_DEMO)
        term.home()
        assert asked(OPENAI).search(term.text()) is None, f"a key found in the {where} was asked for:\n{term.text()}"
        assert OTHER_MARKER.encode("utf-8") not in term.raw
        if where != "keychain":
            assert chain.items() == {}
        term.leave()


def test_ks_with_every_key_found_nothing_is_asked(new: Box) -> None:
    keychain(new)
    with to_the_keys(new, env={OPENAI: OTHER_MARKER, ANTHROPIC: OTHER_MARKER}) as term:
        term.wait_for(USE_THE_DEMO)
        term.home()
        assert "hidden" not in term.text(), term.text()
        term.leave()


def test_ks_with_no_keychain_the_step_says_where_to_set_a_key_and_asks_nothing(new: Box) -> None:
    assert not (new.bin / "security").exists()
    with to_the_keys(new) as term:
        term.wait_for(USE_THE_DEMO)
        term.home()
        text = term.text()
        step = squeeze(text[text.index(KEYS_HEADER) : text.index(REPO_HEADER)])
        assert "hidden" not in step and not any(asked(name).search(step) for name in NAMES), step
        assert re.search(r"(?i)\bset\b[^\n]*\byour shell\b[^\n]*\.env\b", step), f"the step does not say where to set a key:\n{step}"
        term.leave()


# --- the planted marker --------------------------------------------------------------------------


def test_ks_the_typed_key_is_in_no_file_log_transcript_recall_or_command_line(new: Box) -> None:
    """After a key is stored and the chat used and left, the value is nowhere under the test's
    folder but the keychain's own store: not in the state folder (recall, transcript, first-run),
    the server's home and logs, the project, the harness's notes; and no process was started
    with it on its command line."""
    chain = keychain(new)
    with to_the_keys(new) as term:
        answer(term, OPENAI, MARKER)
        answer(term, ANTHROPIC, None)
        term.wait_for(USE_THE_DEMO)
        term.home()
        term.submit("/help")
        term.submit("/doctor")
        term.leave()
    assert chain.items()[OPENAI]["value"] == MARKER
    assert files_holding(new.root, forms(MARKER), but=(chain.store,)) == []
    lines = chain.command_lines()
    assert ["-i"] in lines, lines
    assert not any(value in " ".join(line) for line in lines for value in forms(MARKER)), "the key was on a command line"


def test_ks_after_the_step_the_local_server_names_the_stored_key_found_in_the_keychain(new: Box) -> None:
    from poisson_labs.server import client as lab_client

    chain = keychain(new)
    with to_the_keys(new) as term:
        answer(term, OPENAI, MARKER)
        answer(term, ANTHROPIC, None)
        term.wait_for(USE_THE_DEMO)
        term.home()
        term.leave()
    assert chain.items()[OPENAI]["value"] == MARKER
    folder = new.outside / "keys-check"
    folder.mkdir()
    (folder / "poisson.toml").write_text(f'[system]\nname = "keys-check"\n\n[model]\nkey_env = "{OPENAI}"\n', encoding="utf-8")
    lab = lab_client.find("cli", home=new.home / ".poisson" / "lab", timeout=5.0)
    assert lab is not None, "the first run left no local server"
    made = lab.post("/systems", {"dir": str(folder)})
    assert made.status in (200, 201), (made.status, made.body)
    report = lab.get("/keys")
    assert report.status == 200, report.body
    assert {"name": OPENAI, "needed_for": "model", "found": True, "where": "keychain"} in report.body["keys"], report.body
    for value in forms(MARKER):
        assert value not in report.text and value.encode("utf-8") not in report.raw


# --- one way to the keychain ------------------------------------------------------------------------


def test_ks_every_reader_finds_a_key_where_the_step_stores_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The step's write and every keychain look-up of the lab (the chat's, the local server's key
    report) name one item: the generic password whose service is the variable's name. The value
    goes on standard input, never on a command line."""
    from poisson_labs.chat import _keys as keys
    from poisson_labs.server import _calls as calls
    from poisson_labs.server import _files as files

    folder = tmp_path / "bin"
    folder.mkdir()
    chain = install(folder, tmp_path / "keychain")
    monkeypatch.setenv("PATH", str(folder))
    for name in NAMES:
        monkeypatch.delenv(name, raising=False)
    assert files.keychain_here() is True
    assert files.in_keychain(OPENAI) is False and calls.in_keychain(OPENAI) is False
    assert files.store_in_keychain(OPENAI, MARKER) is True
    assert chain.items() == {OPENAI: {"account": ACCOUNT, "value": MARKER}}
    assert files.in_keychain(OPENAI) is True and calls.in_keychain(OPENAI) is True
    assert keys.where(OPENAI, str(tmp_path), {}) is not None and keys.where(ANTHROPIC, str(tmp_path), {}) is None
    for line in chain.command_lines():
        assert not any(value in " ".join(line) for value in forms(MARKER)), line
    monkeypatch.setenv("PATH", str(tmp_path / "nowhere"))
    assert files.keychain_here() is False and files.store_in_keychain(ANTHROPIC, OTHER_MARKER) is False


# --- plain lines, with what the terminal echoes kept -----------------------------------------------


def plain_with_echo(box: Box, *lines: tuple[str, str], timeout: float = 60) -> tuple[Ran, bytes]:
    """`Box.plain`, keeping what the terminal itself echoed back: standard input is a terminal,
    standard output and standard error are pipes. Each `(shown, line)` is typed once `shown` is
    printed and the chat has gone quiet, then Ctrl-D. Gives the run and every byte the terminal
    wrote back."""
    box._fresh()
    master, slave = pty.openpty()
    out_file, err_file = box.harness / "stdout.txt", box.harness / "stderr.txt"
    echoed = b""
    try:
        with out_file.open("wb") as out, err_file.open("wb") as err:
            child = subprocess.Popen(box.command("call", ()), cwd=str(box.project), env=box.environ(), stdin=slave, stdout=out, stderr=err,  # noqa: S603
                                     start_new_session=True, preexec_fn=_take_terminal)
            os.close(slave)
            slave = -1
            deadline = time.monotonic() + timeout

            def quiet() -> None:
                nonlocal echoed
                size, since = -1, time.monotonic()
                while time.monotonic() < deadline and child.poll() is None:
                    echoed += _drain(master)
                    now = out_file.stat().st_size + err_file.stat().st_size
                    if now != size:
                        size, since = now, time.monotonic()
                    elif time.monotonic() - since > 0.4:
                        return
                    time.sleep(0.05)

            for shown, line in lines:
                while shown not in out_file.read_text(encoding="utf-8", errors="replace") and child.poll() is None and time.monotonic() < deadline:
                    echoed += _drain(master)
                    time.sleep(0.05)
                quiet()
                if child.poll() is None:
                    os.write(master, line.encode("utf-8") + b"\n")
            quiet()
            if child.poll() is None:
                os.write(master, KEY["ctrl-d"])
            while child.poll() is None and time.monotonic() < deadline:
                echoed += _drain(master)
                time.sleep(0.02)
            if child.poll() is None:
                child.kill()
                child.wait()
                raise AssertionError("the chat did not leave:\n" + out_file.read_text(encoding="utf-8"))
            ready, _, _ = select.select([master], [], [], 0.1)
            if ready:
                echoed += _drain(master)
            code = child.returncode
    finally:
        if slave >= 0:
            os.close(slave)
        os.close(master)
    return Ran(code, out_file.read_text(encoding="utf-8"), err_file.read_text(encoding="utf-8")), echoed
