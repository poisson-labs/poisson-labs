"""A read of the lab's server that failed is never taken for "there is none".

The demo asks which comparisons there are, whose each one is, and how the job in hand stands. An
error in place of an answer says nothing of any of them: the command says that the server did not
answer and what to do, starts nothing, shows no other result as the demo's, and still stops the run
it had started.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import kd_look as lk
import kd_support as s
import pytest
from test_kd_look_stays import env_of, run_through, staying, up  # noqa: F401 - `staying` is a fixture

from poisson_labs import cli

samples, lookers = lk.make_fixtures()

SILENT = "The lab's local server stopped answering, so this command stopped. Run the same command again."
FAILED = (503, {"error": "unavailable", "reason": "tool_failed", "sentence": "A tool the lab runs stopped with an error."})
EDITED = "2026-12-31T10:00:00Z"


class Server:
    """The lab's server, by its answers: each path gives its replies in turn, and then its last."""

    def __init__(self, **answers: list[tuple[int, Any]]) -> None:
        self.answers, self.asked = {path.replace("__", "/"): list(held) for path, held in answers.items()}, []

    def get(self, path: str, **_: Any) -> Any:
        from poisson_labs.server.client import Reply

        self.asked.append(path)
        held = next(held for name, held in self.answers.items() if name in path)
        status, body = held.pop(0) if len(held) > 1 else held[0]
        return Reply(status, body)


def comparisons(*names: str, cursor: str | None = None) -> tuple[int, Any]:
    return 200, {"items": [{"name": name, "created_at": "2026-12-31T11:00:00Z"} for name in names], "next_cursor": cursor}


def side(word: str | None) -> tuple[int, Any]:
    return 200, {"demo": {"side": word}}


def own(server: Server) -> tuple[str | None, bool]:
    from poisson_labs.look import _Look

    found: tuple[str | None, bool] = _Look._own_result(server, "desk", EDITED, "change")
    return found


def refused(ask: Callable[[], Any]) -> str:
    from poisson_labs.look import _Refused

    with pytest.raises(_Refused) as stopped:
        ask()
    return " ".join(stopped.value.lines)


def test_a_comparison_whose_side_could_not_be_read_is_not_the_demos() -> None:
    """The newest is a live one. Where its side is read, the demo's own result is the one below it."""
    listed = comparisons("live-2", "demo-1")
    assert own(Server(**{"systems": [listed], "live-2": [side("other")], "demo-1": [side("change")]})) == ("demo-1", True)
    said = refused(lambda: own(Server(**{"systems": [listed], "live-2": [FAILED, side("other")], "demo-1": [side("change")]})))
    assert SILENT in said and FAILED[1]["sentence"] in said


@pytest.mark.parametrize("pages", [[FAILED], [comparisons("live-2", cursor="more"), FAILED]], ids=["the first page", "a later page"])
def test_a_list_that_could_not_be_read_whole_is_not_a_list(pages: list[tuple[int, Any]]) -> None:
    assert SILENT in refused(lambda: own(Server(**{"systems": pages, "live-2": [side("other")]})))


def test_a_list_with_nothing_in_it_is_still_none() -> None:
    assert own(Server(systems=[comparisons()])) == (None, False)


@pytest.mark.parametrize("bad", [FAILED, (404, {"error": "not_found"}), (200, None), (200, {"name": "AA"})],
                         ids=["503", "404", "no document", "no status"])
def test_the_jobs_name_is_kept_until_its_end_is_read(bad: tuple[int, Any], tmp_path: Any) -> None:
    """The name is what the run is stopped by when the command ends."""
    from poisson_labs import demo_story as story
    from poisson_labs.server.client import Reply

    server = Server(**{"jobs": [(200, {"status": "running", "progress": {}}), bad]})
    plan = {"name": "AA", "ready": True, "kind": "baseline", "estimate_usd": "0", "keys": [], "says": [], "episodes": 4}
    server.post = lambda path, body=None, **_: Reply(202, {"name": "AA"}) if path.endswith("/start") else Reply(201, plan)  # type: ignore[attr-defined]
    server.decided_by = lambda: {}  # type: ignore[attr-defined]
    held: list[str | None] = []
    host = SimpleNamespace(running=held.append, DID_NOT_FINISH="it did not finish")
    tale = object.__new__(story.Story)
    tale.screen, tale.lab, tale.host, tale.name, tale.folder = story.Screen(False), server, host, "desk", tmp_path
    tale._asked = lambda *a: True  # type: ignore[method-assign]
    with pytest.raises(story.Stop) as stopped:
        tale.run("baseline", 3)
    assert held[-1] == "AA" and "it did not finish" not in stopped.value.lines


@pytest.mark.server
@pytest.mark.chat
def test_a_run_whose_status_could_not_be_read_is_stopped_as_the_demo_ends(staying: Any) -> None:  # noqa: F811
    """On a server that was up before and goes on after: the run would otherwise go on with it."""
    looker = staying()
    env = up(looker, looker.port)
    (looker.standin / "f11.json").write_text(json.dumps({"delay_ms": 4000}), encoding="utf-8")
    # The plan asks Prove once with nothing played. The second time is the run itself.
    unread = json.dumps({"on": r"^GET /api/v1/jobs/", "from": 1, "times": 1, "once": str(looker.control / "arrived-2")})
    cwd = looker.tmp / "projects"
    cwd.mkdir()
    done = looker.run("--demo", cwd=cwd, env={**env, **env_of(looker), "KD_LOOK_UNREAD": unread})
    flat = " ".join(done.text.split())
    assert done.code == 1 and SILENT in flat and cli.UNEXPECTED not in flat, done.text[-1500:]
    stops = [r["path"] for r in looker.requests() if r["look"] and r["method"] == "POST" and r["path"].endswith("/stop")]
    assert len(stops) == 1, "the run was not stopped by its name"
    s.until(lambda: not any(lk.alive(p) for p in looker.pids()), 8)
    assert not [p for p in looker.pids() if lk.alive(p)], "the run went on after the command ended"
    assert lk.port_listens(looker.port) and len(looker.sweeps(dry=False)) == 1


@pytest.mark.server
@pytest.mark.chat
def test_run_again_with_the_list_unread_starts_nothing_and_the_next_run_shows_the_result(staying: Any) -> None:  # noqa: F811
    looker = staying()
    first = run_through(looker)
    starts = len([r for r in looker.requests() if r["method"] == "POST" and r["path"].endswith("/start")])
    unread = json.dumps({"on": r"^GET .*/comparisons\?", "from": 1, "times": 1})
    done = looker.run("--demo", cwd=first.cwd, env=env_of(looker, KD_LOOK_UNREAD=unread))
    assert done.code == 1 and SILENT in " ".join(done.text.split()), done.text[-1500:]
    assert len(looker.sweeps(dry=False)) == 2, "a run was started again"
    assert len([r for r in looker.requests() if r["method"] == "POST" and r["path"].endswith("/start")]) == starts
    again = looker.run("--demo", cwd=first.cwd, env=env_of(looker))
    assert again.code == 0 and "Here is its result again." in " ".join(again.out.split()), again.text[-1500:]


@pytest.mark.parametrize("bad", [FAILED, (404, {"error": "not_found"}), (200, None)], ids=["503", "404", "no document"])
def test_a_throwaway_whose_system_could_not_be_read_is_not_one_with_no_edit(bad: tuple[int, Any], tmp_path: Any) -> None:
    from poisson_labs import demo_story as story
    from poisson_labs.look import _Host

    made = {"label": "a shorter prompt", "file": "prompts/system.md"}
    throwaway: Any = SimpleNamespace(kept=None)

    def edit(answer: tuple[int, Any]) -> Any:
        return _Host(throwaway, Server(systems=[answer]), "desk").edit(tmp_path)

    assert edit((200, {"demo": {"edited": made}})) == made
    assert edit((200, {"demo": {"edited": None}})) is None and edit((200, {"demo": None})) is None
    with pytest.raises(story.Unread):
        edit(bad)


@pytest.mark.server
@pytest.mark.chat
def test_a_throwaway_demo_whose_system_could_not_be_read_says_the_server_stopped_answering(lookers: Any) -> None:  # noqa: F811
    from poisson_labs import demo as demos

    looker = lookers(with_demo=True)
    cwd = looker.tmp / "projects"
    cwd.mkdir()
    unread = json.dumps({"on": r"^GET /api/v1/systems/[^/?]+$", "from": 1, "times": 9})
    done = looker.run("--demo", "--work", str(looker.tmp / "work"), cwd=cwd, env=looker.env(netoff=True, KD_LOOK_UNREAD=unread))
    flat = " ".join(done.text.split())
    assert done.code == 1 and SILENT in flat, done.text[-1500:]
    assert " ".join(demos.EDIT_NOT_MADE.split()) not in flat, "a read that failed is taken for changes of the person's own"
