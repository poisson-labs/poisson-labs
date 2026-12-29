"""`poisson approve` of a plan held back for scenarios not measured ends on `poisson, then /plan
smoke`. The chat that opens then holds nothing of that plan: it asks the server for it, so that the
smoke is of the scenarios the plan named, and not of the setup's first."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from test_f4_smoke_of_what_is_not_measured import NEXT, chat, plan  # noqa: F401 - a fixture

WAITS = {"reason": "not_measured", "sentence": "Not priced.", "next": NEXT}


def made_before(chat: Any, monkeypatch: pytest.MonkeyPatch, *plans: dict[str, Any]) -> list[str]:  # noqa: F811
    from poisson_labs.server import client

    asked: list[str] = []

    def get(self: Any, path: str, **_: Any) -> Any:
        asked.append(path)
        return SimpleNamespace(status=200, ok=True, body={"items": [{"job": None, "replaced_by": None, **one} for one in plans]})

    monkeypatch.setattr(client.Lab, "get", get)
    return asked


def test_it_is_of_the_scenarios_the_plan_made_before_named(chat: Any, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    made_before(chat, monkeypatch, plan("baseline", WAITS, ["one", "two", "three"]))
    chat.plan(["smoke"])
    assert chat.sent == [NEXT]


def test_a_smoke_that_was_never_started_is_passed_over(chat: Any, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    made_before(chat, monkeypatch, plan("smoke", None, ["one"]), plan("baseline", WAITS, ["one", "two", "three"]))
    chat.plan(["smoke"])
    assert chat.sent == [NEXT]


@pytest.mark.parametrize("newest", [
    {**plan("baseline", WAITS, ["one"]), "job": "cs-agents-base-1"},
    {**plan("baseline", WAITS, ["one"]), "replaced_by": "cs-agents-baseline-2"},
    plan("baseline", None, ["one"]),
    plan("baseline", {**WAITS, "reason": "over_cap"}, ["one"]),
], ids=["started", "revised", "ready", "waits for something else"])
def test_a_plan_that_no_longer_waits_for_it_names_none(chat: Any, monkeypatch: pytest.MonkeyPatch, newest: dict[str, Any]) -> None:  # noqa: F811
    made_before(chat, monkeypatch, newest, plan("baseline", WAITS, ["one", "two", "three"]))
    chat.plan(["smoke"])
    assert chat.sent == [{"kind": "smoke"}]


def test_what_a_plan_of_this_chat_named_is_not_asked_for_again(chat: Any, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    asked = made_before(chat, monkeypatch, plan("baseline", {**WAITS, "next": {"kind": "smoke", "scenarios": ["one"]}}, ["one"]))
    chat.plan(["baseline"])
    chat.plan(["smoke"])
    assert chat.sent[-1] == NEXT and not [path for path in asked if "/plans" in path]
