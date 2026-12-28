"""`/plan smoke` after a plan that is held back for scenarios no conversation has measured.

Such a plan names the smoke that measures them. The chat prints `/plan smoke` as its next step, and
that smoke is then of those scenarios: one that names none is of the setup's first scenario, which
could be measured again and again and never leave the plan ready.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from poisson_labs.server import client
from test_f4_first_run_dashboard import SYSTEM, _session

NEXT = {"kind": "smoke", "scenarios": ["two", "three"]}


def plan(kind: str, held: dict[str, Any] | None, covers: list[str]) -> dict[str, Any]:
    return {"name": f"{SYSTEM}-{kind}-1", "kind": kind, "system": SYSTEM, "ready": held is None, "episodes": len(covers), "estimate_usd": None,
            "cap_usd": "1.00", "covers": covers, "leaves_out": [], "scenarios": None, "says": [], "keys": [], "job": None, "not_ready": held}


@pytest.fixture
def chat(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Any:
    """A chat on a server whose baseline is held back until its scenarios are measured."""
    sent: list[dict[str, Any]] = []
    held: dict[str, Any] = {"unmeasured": True}

    class Lab(client.Lab):
        def post(self, path: str, body: Any = None, **_: Any) -> Any:
            sent.append(body)
            if body["kind"] == "smoke":
                return SimpleNamespace(status=201, ok=True, body=plan("smoke", None, body.get("scenarios") or ["one"]))
            waits = {"reason": "not_measured", "sentence": "Not priced: 2 of its 3 scenarios.", "next": NEXT} if held["unmeasured"] else None
            waits = held.get("waits", waits)
            return SimpleNamespace(status=201, ok=True, body=plan("baseline", waits, ["one", "two", "three"]))

    monkeypatch.setattr(client, "find", lambda word, **_: Lab(7878, "token", "install", word, tmp_path))
    session = _session(tmp_path)
    session.system = SYSTEM
    began: list[bool] = []
    session._start_on_y = lambda lab, plan, **_: ("job", None) if began else None
    session.runs = SimpleNamespace(follow=lambda *a, **k: None)
    return SimpleNamespace(plan=session._plan, sent=sent, lines=session.out.lines, began=began, held=held, session=session)


def test_the_next_step_is_said_and_measures_what_the_plan_named(chat: Any) -> None:
    chat.plan(["baseline"])
    assert [line.split() for line in chat.lines if line.split()[:1] == ["next"]] == [["next", "/plan", "smoke"]], chat.lines
    chat.plan(["smoke"])
    assert chat.sent == [{"kind": "baseline"}, NEXT]


def test_it_stays_what_smoke_means_until_one_is_started(chat: Any) -> None:
    chat.plan(["baseline"])
    chat.plan(["smoke"])
    chat.began.append(True)
    chat.plan(["smoke"])
    chat.plan(["smoke"])
    assert chat.sent[1:] == [NEXT, NEXT, {"kind": "smoke"}]


def test_a_later_plan_that_waits_for_nothing_takes_it_back(chat: Any) -> None:
    chat.plan(["baseline"])
    chat.held["unmeasured"] = False
    chat.plan(["baseline"])
    chat.plan(["smoke"])
    assert chat.sent[2] == {"kind": "smoke"}


def test_a_smoke_asked_for_first_is_of_the_first_scenario_as_before(chat: Any) -> None:
    chat.plan(["smoke"])
    assert chat.sent == [{"kind": "smoke"}]


SIZED = "/plan baseline --replicates 161"


@pytest.mark.parametrize(("typed", "waits", "offered"), [
    (["baseline"], {"reason": "prove_refused", "sentence": "Too small.", "next": SIZED}, SIZED),
    (["baseline", "--replicates", "200"], {"reason": "not_measured", "sentence": "Not priced.", "next": NEXT}, "/plan baseline --replicates 200"),
    (["baseline"], None, "/plan baseline"),
], ids=["at the size Prove asks for", "as it was typed", "one that was ready"])  # fmt: skip
def test_the_answer_after_it_offers_the_baseline_that_would_start(chat: Any, typed: list[str], waits: Any, offered: str) -> None:
    """With no baseline yet the answer's next step is `/plan baseline`. After one was refused as too
    small, or held back until its scenarios are measured, that line would be refused again."""
    chat.held["waits"] = waits
    chat.plan(typed)
    chat.plan(["smoke"])
    assert chat.session.next_line("/plan baseline") == offered
    assert chat.session.next_line("/plan compare") == "/plan compare" and chat.session.next_line(None) is None


def test_the_answer_prints_that_line_and_enter_runs_it(chat: Any) -> None:
    chat.held["waits"] = {"reason": "prove_refused", "sentence": "Too small.", "next": SIZED}
    chat.plan(["baseline"])
    del chat.lines[:]
    session = chat.session
    answer = session.words.not_measured()
    assert answer.next == "/plan baseline"
    session.results._show(SimpleNamespace(origin="http://localhost:7878"), answer, item=None, label=None, question=None, kind="verdict")
    assert ["next", *SIZED.split()] in [line.split() for line in chat.lines], chat.lines
    assert session.next == SIZED
