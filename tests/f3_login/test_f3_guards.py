"""What every other test here stands on: nothing leaves this machine and each try is written down,
the real keychain is never started, and time is the tests' own."""

from __future__ import annotations

import socket
import subprocess
import sys

import f3_support as s
import pytest
from f3_support import Box


def python(box: Box, text: str, **env: str) -> tuple[str, list[dict]]:
    """A few lines of Python under the guard: what they printed, and what was written down."""
    before = box.log.stat().st_size
    done = subprocess.run([sys.executable, "-c", text], cwd=box.project, env=box.environ(env), capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    return done.stdout.strip(), box.events(before)


@pytest.mark.parametrize(("try_it", "kind", "host"), [
    ("socket.create_connection(('cloud.poissonlabs.ai', 443), timeout=5)", "looked up", "cloud.poissonlabs.ai"),
    ("http.client.HTTPSConnection('cloud.poissonlabs.ai', 443, timeout=5).request('GET', '/')", "looked up", "cloud.poissonlabs.ai"),
    ("urllib.request.urlopen('https://cloud.poissonlabs.ai:443/', timeout=5)", "looked up", "cloud.poissonlabs.ai"),
    ("socket.create_connection(('192.0.2.7', 443), timeout=5)", "refused", "192.0.2.7"),
    ("socket.create_connection(('localhost', 443), timeout=5)", "looked up", "localhost"),
], ids=["a socket", "http.client", "urllib", "a number", "localhost by name"])
def test_a_call_out_is_refused_and_its_host_and_port_written_down(box: Box, try_it: str, kind: str, host: str) -> None:
    out, events = python(box, f"import http.client, socket, urllib.request\ntry:\n    {try_it}\nexcept OSError as e:\n    print('refused', e)")
    assert out.startswith("refused") and "allow no network" in out
    assert [(e["kind"], e["host"], e["port"]) for e in events if e["kind"] != "program"] == [(kind, host, 443)]


def test_a_call_to_this_machine_goes_through_and_is_written_down(box: Box) -> None:
    with socket.create_server(("127.0.0.1", 0)) as server:
        port = server.getsockname()[1]
        _, events = python(box, f"import socket\nsocket.create_connection(('127.0.0.1', {port}), timeout=30).close()")
    assert [(e["kind"], e["host"], e["port"], e["waits"]) for e in events] == [("connected", "127.0.0.1", port, 30)]


@pytest.mark.parametrize("start", [
    "subprocess.run(['/usr/bin/security', 'help'])",
    "subprocess.Popen('/usr/bin/security help', shell=True)",
    "subprocess.run(['/usr/bin/env', '/usr/bin/security', 'help'])",
    "os.system('/usr/bin/security help')",
    "os.execv('/usr/bin/security', ['security', 'help'])",
    "os.posix_spawn('/usr/bin/security', ['security', 'help'], dict(os.environ))",
], ids=["run", "a shell", "through env", "system", "exec", "posix_spawn"])
def test_the_real_keychains_program_is_never_started_and_a_try_fails_the_test(tmp_path, start: str) -> None:
    box = Box(tmp_path / "another")
    out, _ = python(box, f"import os, subprocess\ntry:\n    {start}\n    print('started')\nexcept PermissionError as e:\n    print(e)")
    assert out == "the tests of signing in never start the real keychain"
    with pytest.raises(AssertionError, match="the real keychain's program was started"):
        box.close()


def test_a_process_a_command_starts_is_guarded_too(box: Box) -> None:
    inner = "import socket\ntry:\n    socket.create_connection(('192.0.2.7', 443), timeout=5)\nexcept OSError:\n    pass"
    _, events = python(box, f"import subprocess, sys\nsubprocess.run([sys.executable, '-c', {inner!r}], check=True)")
    assert [(e["host"], e["port"]) for e in events if e["kind"] == "refused"] == [("192.0.2.7", 443)]


def test_every_program_is_written_down_with_its_arguments_and_environment(box: Box) -> None:
    _, events = python(box, "import subprocess\nsubprocess.run(['/bin/echo', 'a-word'], env={'A_NAME': 'a-value'})\nsubprocess.run(['/bin/echo'])",
                       ANOTHER="held")
    first, second = [e for e in events if e["kind"] == "program" and e["event"] == "subprocess.Popen"]
    assert (first["argv"], first["env"]) == (["/bin/echo", "a-word"], {"A_NAME": "a-value"})
    assert second["env"]["ANOTHER"] == "held", "with no environment given, it is the starting process's own"


def test_a_file_under_the_cloud_folder_is_written_down_when_opened(box: Box) -> None:
    box.cloud_folder.mkdir(parents=True)
    box.account_file.write_text("{}", encoding="utf-8")
    _, events = python(box, f"open({str(box.account_file)!r}).close()\nopen({str(box.project)!r} + '/x', 'w').close()")
    assert [e["path"] for e in events if e["kind"] == "cloud file"] == [str(box.account_file)]


def test_a_wait_is_cut_short_and_what_it_was_told_is_written_down(box: Box) -> None:
    with socket.create_server(("127.0.0.1", 0)) as server:
        port = server.getsockname()[1]
        out, events = python(box, f"import socket\nc = socket.create_connection(('127.0.0.1', {port}), timeout=30)\n"
                                  "try:\n    c.recv(1)\nexcept TimeoutError:\n    print('gave up')", F3_TIMEOUT="0.2")
    assert out == "gave up" and events[-1]["waits"] == 30


def test_the_clock_stands_still_until_it_is_moved(box: Box) -> None:
    cloud = box.cloud()
    first = cloud.now()
    assert first == cloud.now() == s.START
    box.clock.advance(90)
    assert (cloud.now() - first).total_seconds() == 90


def test_a_secret_is_seen_in_each_form_it_could_be_written_in() -> None:
    import base64

    secret = f"pc_cli_{s.MARK}0123"
    assert all(s.marked(form) for form in (secret, secret.encode().hex(), secret.encode().hex().upper(), base64.b64encode(secret.encode()),
                                           base64.b64encode(b"x" + secret.encode()), base64.b64encode(b"xy" + secret.encode())))
    assert not s.marked("a text with no secret in it: pc_cli_0123")


def the_chat(box: Box, **env: str) -> s.Ran:
    return box.at_terminal(typed=["/cloud\n", "/exit\n"], env={"TERM": "dumb", **env}, rest=s.END)


def an_approval(box: Box, **env: str) -> s.Ran:
    return box.at_terminal("approve", "cs-agents-compare-9-plan", env=env, rest="y\n")


@pytest.mark.parametrize("run", [the_chat, an_approval], ids=["the chat", "poisson approve"])
def test_a_try_at_the_real_keychain_from_the_chat_or_an_approval_fails_the_test(tmp_path, run) -> None:
    box = Box(tmp_path / "another")
    lab, cloud = box.lab(), box.cloud()
    box.sends(cloud)
    lab.made("cs-agents-compare-4")
    lab.plan()
    box.clock.advance(5)
    run(box, F3_SECURITY=s.KEYCHAIN)
    assert cloud.received("C1") == [], "a token was read though the keychain was never started"
    with pytest.raises(AssertionError, match="the real keychain's program was started"):
        box.close()
