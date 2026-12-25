"""A run the demo asked for is not left going when the command stops, though the answer that said
it had started was lost; and another program on the port of a server that is gone is not taken
for the lab's.

A job has its plan's name, so a start whose answer never came is stopped by that name. The start
itself is still sent once.
"""

from __future__ import annotations

import http.server
import os
import threading
import time
from pathlib import Path
from typing import Any

import kd_look as lk
import kd_support as s
import pytest
from test_kd_look_stays import Kept, env_of, lab_home, lookers, slowed, staying  # noqa: F401 - `lookers` and `staying` are fixtures

SILENT = "The lab's local server stopped answering, so this command stopped. Run the same command again."

#: Put before the look's own watcher on its import path: the server gets the call and answers it,
#: and the look never reads the answer to its first start.
LOSES = """
import os, sys
spy = {spy!r}
with open(spy, encoding="utf-8") as f:
    exec(compile(f.read(), spy, "exec"), {{"__name__": "spy", "__file__": spy}})
if "look" in sys.argv + list(getattr(sys, "orig_argv", [])):
    import http.client
    request, answer, lost = http.client.HTTPConnection.request, http.client.HTTPConnection.getresponse, []
    def _request(self, method, url, *a, **k):
        self._loses = method == "POST" and url.endswith("/start") and not lost
        return request(self, method, url, *a, **k)
    def _getresponse(self, *a, **k):
        reply = answer(self, *a, **k)
        if self._loses:
            lost.append(1)
            open({mark!r}, "w").close()
            {then}
            raise ConnectionResetError(54, "Connection reset by peer")
        return reply
    http.client.HTTPConnection.request, http.client.HTTPConnection.getresponse = _request, _getresponse
"""


def losing(looker: Any, then: str = "pass") -> dict[str, str]:
    """The environment of a look that loses the answer to its first start."""
    folder = looker.tmp / "loses"
    folder.mkdir()
    (folder / "sitecustomize.py").write_text(
        LOSES.format(spy=str(lk.SPY / "sitecustomize.py"), mark=str(looker.tmp / "lost"), then=then), encoding="utf-8")
    env = env_of(looker)
    env["PYTHONPATH"] = os.pathsep.join([str(folder), env["PYTHONPATH"]])
    return env


def jobs(looker: Any) -> dict[str, tuple[str, str | None]]:
    held = {}
    for file in (lab_home(looker) / "jobs").glob("*/job.json"):
        job = s.read_json(file)
        job = job.get("job", job)
        held[job["name"]] = (job["status"], job.get("stop_reason"))
    return held


@pytest.mark.chat
@pytest.mark.server
def test_a_run_whose_start_was_not_answered_is_stopped_with_the_command(staying: Any) -> None:  # noqa: F811
    """The server took the start and its answer was lost. The command says the server stopped
    answering, and the run it had asked for is stopped, as a person stops one."""
    looker = staying()
    slowed(looker, True)
    demo = Kept(looker, env=losing(looker))
    assert demo.end() == 1, demo.text[-1500:]
    assert (looker.tmp / "lost").exists() and SILENT in " ".join(demo.text.split()), demo.text[-1500:]
    deadline = time.monotonic() + 15
    while any(status in ("queued", "running") for status, _ in jobs(looker).values()) and time.monotonic() < deadline:
        time.sleep(0.1)
    held = jobs(looker)
    assert len(held) == 1 and list(held.values()) == [("stopped", "person")], f"the run goes on after the command ended: {held}"
    starts = [r for r in looker.requests() if r["look"] and r["method"] == "POST" and r["path"].endswith("/start")]
    assert len(starts) == 1, "the start was sent more than once"


@pytest.mark.chat
@pytest.mark.server
def test_ctrl_c_before_the_start_is_answered_stops_the_run_too(staying: Any) -> None:  # noqa: F811
    looker = staying()
    slowed(looker, True)
    demo = Kept(looker, env=losing(looker, then="os.kill(os.getpid(), 2); __import__('time').sleep(5)"))
    assert demo.end() == 130, demo.text[-1500:]
    deadline = time.monotonic() + 15
    while any(status in ("queued", "running") for status, _ in jobs(looker).values()) and time.monotonic() < deadline:
        time.sleep(0.1)
    assert list(jobs(looker).values()) == [("stopped", "person")], jobs(looker)


class _Host:
    """What `Story.run` asks of the command, writing down the job it is told of."""

    def __init__(self) -> None:
        self.told: list[str | None] = []

    def running(self, job: str | None) -> None:
        self.told.append(job)

    def is_the_demos(self, folder: Path) -> bool:
        return True


def test_a_start_that_was_refused_leaves_no_run_to_stop(monkeypatch: pytest.MonkeyPatch) -> None:
    """A refused start made no run of this command's, so nothing of its name is stopped."""
    from types import SimpleNamespace

    from poisson_labs import demo_story as story

    plan = {"name": "airline-support-base-1", "episodes": 1}
    answers = [SimpleNamespace(status=201, body=plan), SimpleNamespace(status=409, body={}, sentence=lambda: "Refused.")]
    lab = SimpleNamespace(post=lambda *a, **k: answers.pop(0), decided_by=dict)
    host = _Host()
    monkeypatch.setattr(story, "free_replay", lambda held: True)
    tale = SimpleNamespace(screen=None, lab=lab, name="airline-support", folder=Path("."), host=host)
    with pytest.raises(story.Stop):
        story.Story.run(tale, "baseline", 3)
    assert host.told[-1:] in ([], [None]), host.told


@pytest.mark.chat
@pytest.mark.server
def test_a_web_server_on_the_old_port_sends_the_demo_to_a_free_one(staying: Any) -> None:  # noqa: F811
    """The lab's server was killed, and a program that answers every address with a page now holds
    its port. The demo is not laid through it, it is given no token, and the lab's server is
    started on a free port."""
    looker = staying()
    seen: list[str] = []

    class Page(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            seen.append(str(dict(self.headers.items())))
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", "15")
            self.end_headers()
            self.wfile.write(b"<html>ok</html>")

        do_POST = do_GET

        def log_message(self, *args: Any) -> None:
            pass

    other = http.server.ThreadingHTTPServer(("127.0.0.1", looker.port), Page)
    threading.Thread(target=other.serve_forever, daemon=True).start()
    home = lab_home(looker)
    home.mkdir(parents=True, mode=0o700)
    token = "d" * 64
    (home / "service.token").write_text(token + "\n", encoding="utf-8")
    (home / "install").write_text("ins_" + "1" * 26 + "\n", encoding="utf-8")
    (home / "service.address").write_text(f"http://127.0.0.1:{looker.port}/api/v1\n", encoding="utf-8")
    try:
        demo = Kept(looker)
        assert demo.end() == 0, demo.text[-1500:]
    finally:
        other.shutdown()
        other.server_close()
    assert f"Port {looker.port} is in use by another program on this machine" in " ".join(demo.text.split())
    assert demo.shown().address()[1] != looker.port
    assert seen and not any(token in one for one in seen), "the program was sent the lab's token"
