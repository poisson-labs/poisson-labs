"""A rule on how the customer ended the conversation needs the customer that says it.

`customer_version = 1`, which a file that gives none has, ends on `[DONE]` and says no reason, so no
rule on `ended` can ever match there and a conversation that went well is counted as out of turns.
Such a file is refused at the rule's line, with the line to add. The skill a coding agent writes a
file from holds that line, and tells it to ask the person which customers must be refused.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

import f9_support as s
from test_f9_agent import skill_bytes
from test_f9_must_be_refused import gym, refused

VERSION = re.compile(r"(?m)^customer_version = 2.*\n")
SAID = "a rule on ended needs customer_version = 2 under [conversation]: a customer of version 1 does not say why it ended."


@pytest.mark.parametrize("version", ["", "customer_version = 1\n"], ids=["not given", "one"])
def test_a_rule_on_ended_with_version_one_is_refused_at_its_line(served, tmp_path: Path, version: str) -> None:
    lab, repo = served(), gym(tmp_path / "gym-desk")
    lab.register(repo.folder)
    whole = s.accepted_text(s.propose(repo.folder))
    assert len(VERSION.findall(whole)) == 1
    text = VERSION.sub(version, whole)
    at = 1 + next(index for index, line in enumerate(text.splitlines()) if line.startswith('when = "ended"'))
    (problem,) = lab.api.post("/setup/check", {"system": "gym-desk", "text": text}).must_be(200).json["problems"]
    assert problem["line"] == at and problem["key"] == "rule.when" and problem["sentence"].endswith(SAID)
    assert lab.accept("gym-desk", text).status == 400
    assert lab.api.post("/setup/check", {"system": "gym-desk", "text": whole}).must_be(200).json["problems"] == []


def test_version_one_with_no_such_rule_is_taken(served, tmp_path: Path) -> None:
    lab, repo = served(), gym(tmp_path / "gym-desk")
    lab.register(repo.folder)
    text = VERSION.sub("", s.accepted_text(s.propose(repo.folder)))
    text = re.sub(r'when = "ended".*\nvalue = "([a-z_]+)"', r'when = "result_contains"\nvalue = "\1"', text)
    assert lab.api.post("/setup/check", {"system": "gym-desk", "text": text}).must_be(200).json["problems"] == []


def test_the_skill_writes_the_version_and_a_customer_who_must_be_refused() -> None:
    text = skill_bytes().decode("utf-8")
    form = next(one for one in map(s.toml, re.findall(r"```toml\n(.*?)```", text, re.S)) if "conversation" in one)
    assert form["conversation"]["customer_version"] == 2
    one = form["scenarios"][1]["id"]
    assert form["rule"][:2] == refused(one) and all("scenarios" not in rule for rule in form["rule"][2:])
    said = " ".join(text.split())
    assert "ask which of them must be refused" in said and "never pick one yourself" in said
