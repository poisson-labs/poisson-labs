"""The chat's printed steps lead from the first conversation to the baseline, on a real local server.

Each customer is talked with once: `/plan smoke` is of the customers no conversation has measured,
also where no other plan was made in between, and the step after a conversation that a baseline
waited for is that baseline.
"""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pytest

import pp_support as pp


class Out:
    """A terminal that answers every question with `y`, and keeps each line it is given."""

    script, above, on_interrupt, answered = False, None, None, "y"

    def __init__(self) -> None:
        self.lines: list[str] = []
        self.stream = io.StringIO()

    def emit(self, items: Any) -> list[str]:
        said = ["".join(str(getattr(one, part, None) or "") for part in ("prefix", "text")) for one in items]
        self.lines += said
        return said

    def ask(self, question: str) -> bool:
        return True

    def __getattr__(self, name: str) -> Any:
        return lambda *a, **k: None


@pytest.fixture
def chat(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Any:
    """Chats on a world's server. `say` types a line and waits for the run it started; `steps` are
    the next steps the chat printed since the last line."""
    from poisson_labs import client as reading
    from poisson_labs.chat._session import Session
    from poisson_labs.server import client

    class Chat:
        def __init__(self, world: Any) -> None:
            self.world = world
            lab = client.Lab(urlsplit(world.backend.address).port, world.backend.token, world.backend.install, "chat", world.home)
            monkeypatch.setattr(client, "find", lambda *a, **k: lab)
            monkeypatch.setattr(client, "open_page", lambda *a, **k: ("http://localhost/", True))
            self.opened()

        def opened(self) -> None:
            self.out = Out()
            self.session = Session(str(self.world.folder), self.out, {"XDG_STATE_HOME": str(tmp_path / "state"), "HOME": str(tmp_path)})
            self.session.system = self.world.sys
            self.session.results._api = lambda: reading.Through(client.find("chat"))
            self.session.runs.follow = self.follow
            self.session.send_results = lambda *a, **k: None

        def follow(self, job: str, demo: Any = None, after: Any = None) -> None:
            ended = self.world.wait(job, 120.0)
            assert ended["status"] == "done", (ended, self.world.log(job))
            lab = client.find("chat")
            if after is not None:
                after(lab)
            else:
                self.session.ended(lab, demo, ended["kind"], (ended.get("result") or {}).get("name"))

        def say(self, line: str) -> list[str]:
            del self.out.lines[:]
            name, *args = line.split()
            self.session._command(name, args, None)
            return [" ".join(one.split()[1:]) for one in self.out.lines if one.split()[:1] == ["next"]]

        def talked_with(self) -> list[list[str]]:
            plans = self.world.api.items(f"/systems/{self.world.sys}/plans")
            return [one["covers"] for one in reversed(plans) if one["kind"] == "smoke" and one["job"] is not None]

    return Chat


@pytest.mark.parametrize("anew", [False, True], ids=["in one chat", "each in a new chat"])
def test_the_printed_steps_reach_the_baseline_with_no_customer_twice(worlds: Any, chat: Any, anew: bool) -> None:
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A, pp.B, pp.C)})
    one = chat(world)
    one.say("/plan smoke")
    if anew:
        one.opened()
    assert one.say("/plan smoke") == ["/plan baseline"], one.out.lines
    assert one.talked_with() == [[pp.A], [pp.B, pp.C]]
    assert (world.planned(kind="baseline")["not_ready"] or {}).get("reason") != "not_measured"


@pytest.mark.parametrize("typed", ["/plan baseline", "/plan smoke"], ids=["the baseline is asked for", "a smoke is asked for"])
@pytest.mark.parametrize("anew", [False, True], ids=["in one chat", "each in a new chat"])
def test_a_customer_added_later_is_talked_with_once_and_then_the_baseline(worlds: Any, chat: Any, typed: str, anew: bool) -> None:
    """There is a baseline, and it never ran the new customer: a comparison is not the next step."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A, pp.B)})
    pp.smoke(world, pp.A, pp.B)
    assert pp.ended(world, world.planned(kind="baseline"))["status"] == "done"
    world.relay(scenarios=pp.scenarios(pp.A, pp.B, pp.C))
    one = chat(world)
    steps = one.say(typed)
    if typed == "/plan baseline":
        assert steps == ["/plan smoke"], one.out.lines
        if anew:
            one.opened()
        steps = one.say("/plan smoke")
    assert one.talked_with() == [[pp.A, pp.B], [pp.C]]
    assert steps == ["/plan baseline"] and one.session.next == "/plan baseline", one.out.lines
    assert (world.planned(kind="baseline")["not_ready"] or {}).get("reason") != "not_measured"


def test_a_first_conversation_that_measured_nothing_is_held_again_alone(worlds: Any, chat: Any) -> None:
    """While no customer is measured the first conversation is still one conversation."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A, pp.B)})
    one = chat(world)
    one.say("/plan smoke")
    job = world.api.items(f"/systems/{world.sys}/plans")[0]["job"]
    pp.put_lines(world, job, [])
    one.say("/plan smoke")
    assert one.talked_with() == [[pp.A], [pp.A]]
