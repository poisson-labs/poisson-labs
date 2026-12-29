"""The chat's first setup asks what `poisson init` asks of an agent that holds a conversation: which
of its customers must be refused, under a numbered list with what each one wants. An answer is
needed, and the block the person accepts then holds the rules of the ones they named."""

from __future__ import annotations

import tomllib
from typing import Any

import pytest

import test_f4_first_rule as first

COUNTED = "a conversation counts as resolved when the simulated customer says it got what it asked for."
ASK = "which of these customers must be refused? type their numbers, or none:"
SAID = "refund-unused: resolved when the customer gives up, unresolved when it gets what it asked for."
AT_A_TERMINAL = "at a terminal, poisson init asks which customers must be refused."
ENDINGS = "".join(f'[[rule]]\noutcome = "{outcome}"\nwhen = "ended"\nvalue = "{ended}"\n\n'
                  for ended, outcome in (("goal_met", "resolved"), ("gave_up", "unresolved"), ("unknown", "unresolved")))
CUSTOMERS = "".join(f'[[scenarios]]\nid = "{one}"\ninput = "Hello."\npersona = "A member."\ngoal = "{goal}"\n\n'
                    for one, goal in (("freeze", "Freeze it."), ("refund-unused", "Get the year back.")))
TEXT = ('schema = "poisson.setup/2"\n\n[system]\nname = "desk"\nid = "desk"\n\n[entry]\nkind = "conversation"\n\n[conversation]\n'
        f'turn_target = "agent:reply"\nhorizon = 8\nsimuser_model = "gpt-4.1"\ncustomer_version = 2\n\n{CUSTOMERS}[outcomes]  # confirm\n'
        f'success = "resolved"\nfailure = ["unresolved", "max_turns", "app_error"]\ndefault = "max_turns"\n\n{ENDINGS}[cap]\n')


@pytest.fixture(autouse=True)
def a_conversation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(first, "TEXT", TEXT)
    monkeypatch.setattr(first, "NOT_FOUND", [])


def scoped(text: str) -> list[tuple[Any, ...]]:
    return [(one["value"], one["outcome"]) for one in tomllib.loads(text)["rule"] if one.get("scenarios") == ["refund-unused"]]


@pytest.mark.parametrize("keys", ["aaaa", "A"], ids=["block by block", "accept all"])
def test_the_chat_asks_until_it_is_answered_and_writes_the_rules(keys: str) -> None:
    done, said, out, lab = first.walk(keys, "", "3", "2", "2.00")
    assert done and out.asked == [ASK, ASK, ASK, "cap, in dollars:"]
    assert said.index(" 3 of 4") < said.index(COUNTED) < said.index("2  refund-unused  Get the year back.") < said.index(SAID)
    assert said.index(SAID) < said.index('+ scenarios = ["refund-unused"]'), "the rules are not shown before they are accepted"
    assert scoped(lab.wrote[0]) == [("goal_met", "unresolved"), ("gave_up", "resolved")]
    assert [one.get("scenarios") for one in tomllib.loads(lab.wrote[0])["rule"]] == [["refund-unused"]] * 2 + [None] * 3


def test_none_is_an_answer_and_adds_no_rule() -> None:
    done, _, _, lab = first.walk("aaaa", "none", "2.00")
    assert done and len(tomllib.loads(lab.wrote[0])["rule"]) == 3


def test_the_end_of_input_at_the_question_writes_nothing() -> None:
    done, _, _, lab = first.walk("aa", None)
    assert not done and lab.wrote == []


def test_script_mode_asks_nothing_and_says_where_it_is_asked() -> None:
    done, said, out, lab = first.walk("", script=True)
    assert not done and out.asked == [] and lab.wrote == [] and AT_A_TERMINAL in said


class Pending:
    """A server whose one change adds a customer to a file already answered for."""

    def __init__(self) -> None:
        from poisson_labs.server._setup import hunk_text

        self.text = TEXT
        new = '[[scenarios]]\nid = "free-month"\ninput = "Hello."\ngoal = "Get a month free."\n\n'
        self.sent: list[Any] = []
        self.change = {"id": "chg", "alters": "meaning", "evidence": [], "hunk": hunk_text(TEXT, {"old": "[outcomes]", "new": new + "[outcomes]"})}

    def get(self, path: str) -> first.Reply:
        return first.Reply(200, {"items": [self.change], "applied": []} if path.endswith("/changes") else {"text": self.text})

    def post(self, path: str, body: Any = None) -> first.Reply:
        self.sent.append((path.rsplit("/", 1)[1], body))
        return first.Reply(200, {})

    def decided_by(self) -> dict[str, Any]:
        return {}


@pytest.mark.parametrize(("typed", "sent"), [("1", [["free-month"]]), ("none", [[]]), (None, [])])
def test_a_customer_added_later_is_asked_about_alone(typed: str | None, sent: list[Any]) -> None:
    from poisson_labs.chat._review import Review

    said: list[Any] = []

    class Session:
        out = first.Out(["a"], [typed])
        next: Any = None

        def emit(self, items: list[Any]) -> None:
            said.extend(items)

    lab = Pending()
    Review(Session())._changes(lab, "desk")
    shown = "\n".join(f"{item.prefix}{item.text}" for item in said)
    assert "1  free-month  Get a month free." in shown and "2  " not in shown and Session.out.asked == [ASK]
    assert [body.get("must_be_refused") for kind, body in lab.sent if kind == "accept"] == sent
