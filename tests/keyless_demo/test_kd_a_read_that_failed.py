"""A read of the lab's server that failed is never taken for "there is none".

The demo asks which comparisons there are and whose each one is. An error in place of an answer says
nothing of either: the command says that the server did not answer and what to do, starts nothing,
and shows no other result as the demo's.
"""

from __future__ import annotations

import json
from collections.abc import Callable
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
