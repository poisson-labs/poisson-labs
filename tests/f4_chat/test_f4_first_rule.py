"""The chat's first setup asks what `poisson init` asks of an agent that answers in its own words:
one word or phrase every good answer holds, or Enter to start with any answer at all. The block the
person accepts then holds a rule, so the walk can end with a written file."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from typing import Any

import pytest

ASKED = "a word or phrase that every good answer holds, or Enter to start with any answer at all:"
HEARD = "your agent answers in its own words, so its code does not say which answers are good."
UNDER = "this start tells an answer from no answer."
TEXT = ('schema = "poisson.setup/2"\n\n[system]\nname = "desk"\nid = "desk"\n\n[entry]\nkind = "call"\ntarget = "agent:answer"\n\n'
        '[[scenarios]]  # confirm\nid = "late-parcel"\ninput = "Order 9 is late."\n\n[outcomes]  # confirm\n\n[cap]\n')
NOT_FOUND = [{"what": "outcomes", "looked_for": "a fixed reply", "route": "write it"}, {"what": "success", "looked_for": "a word", "route": "write it"}]


@dataclass
class Reply:
    status: int
    body: Any

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300


@dataclass
class Lab:
    wrote: list[str] = field(default_factory=list)

    def post(self, path: str, body: Any = None) -> Reply:
        if path.endswith("/setup/proposals"):
            return Reply(202, {"name": "read-1"})
        missing = "[[rule]]" not in body["text"]
        return Reply(200, {"problems": [{"line": None, "key": "rule", "sentence": "[rule] is missing."}] if missing else []})

    def get(self, path: str) -> Reply:
        blocks = [{"block": name, "findings": [], "not_found": NOT_FOUND if name == "outcomes" else []}
                  for name in ("system", "scenarios", "outcomes", "cap")]
        return Reply(200, {"status": "done", "result": {"proposal": {"text": TEXT, "blocks": blocks}}})

    def put(self, path: str, body: Any) -> Reply:
        self.wrote.append(body["text"])
        return Reply(200, {})

    def decided_by(self) -> dict[str, Any]:
        return {}


@dataclass
class Out:
    """A terminal: the keys typed at the blocks, and the lines typed at the questions."""

    keys: list[str]
    typed: list[str | None]
    script: bool = False
    asked: list[str] = field(default_factory=list)

    def choose(self, line: str, allowed: str) -> str:
        return self.keys.pop(0)

    def read_line(self, prompt: str) -> str | None:
        self.asked.append(prompt.strip())
        return self.typed.pop(0)


def walk(keys: str, *typed: str | None, script: bool = False) -> tuple[bool, str, Out, Lab]:
    from poisson_labs.chat._review import Review

    said: list[Any] = []

    class Session:
        out = Out(list(keys), list(typed), script)

        def emit(self, items: list[Any]) -> None:
            said.extend(items)

    lab = Lab()
    done = Review(Session()).propose(lab, "desk")
    return done, "\n".join(f"{item.prefix}{item.text}" for item in said), Session.out, lab


@pytest.mark.parametrize("keys", ["aaaa", "A"], ids=["block by block", "accept all"])
@pytest.mark.parametrize(("phrase", "success", "kind"), [("on its way", "resolved", "result_regex"), ("", "answered", "result_regex"),
                                                         ("   ", "answered", "result_regex")])
def test_the_chat_asks_and_writes_the_file(keys: str, phrase: str, success: str, kind: str) -> None:
    done, said, out, lab = walk(keys, phrase, "2.00")
    assert done and out.asked == [ASKED, "cap, in dollars:"]
    held = tomllib.loads(lab.wrote[0])
    assert held["outcomes"]["success"] == success and [one["when"] for one in held["rule"]] == [kind]
    assert said.index(" 3 of 4") < said.index(HEARD) < said.index("+ success")
    assert (UNDER in said) is (success == "answered")
    assert "[rule] is missing" not in said


def test_the_end_of_input_at_the_question_writes_nothing() -> None:
    done, said, _, lab = walk("aa", None)
    assert not done and lab.wrote == []


def test_script_mode_asks_nothing_and_shows_what_to_add() -> None:
    done, said, out, lab = walk("", script=True)
    assert not done and out.asked == [] and lab.wrote == []
    assert HEARD in said and "value = '(?i)a word or phrase that every good answer holds'" in said
