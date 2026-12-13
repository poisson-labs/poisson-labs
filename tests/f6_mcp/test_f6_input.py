"""F6.8 and F6.9: what the tool takes, and what it hands the downstream layer."""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from f6_support import DOCUMENT_SCHEMA, KEYS, REFUSAL_KEYS, Box

VALUE = "zq9-value"  # never to be repeated in a sentence

#: (what is wrong, the input, the reason word, the key the sentence names): F6.8's five kinds of
#: wrong input, each paired with one of the four reason words.
WRONG = [
    ("an unknown key", {"ask": "node", "node": "service-1", "verdict": VALUE}, "unknown_field", "verdict"),
    ("an unknown key beside brief", {"ask": "working_tree", "brief": True, "cache": VALUE}, "unknown_field", "cache"),
    ("no ask", {"node": VALUE}, "missing_field", "ask"),
    ("nothing at all", {}, "missing_field", "ask"),
    ("node without its name", {"ask": "node"}, "missing_field", "node"),
    ("files without files", {"ask": "files"}, "missing_field", "files"),
    ("an ask outside the four", {"ask": VALUE}, "bad_value", "ask"),
    ("an ask that is another tool's name", {"ask": "plan"}, "bad_value", "ask"),
    ("since on a files question", {"ask": "files", "files": ["a.py"], "since": VALUE}, "wrong_field", "since"),
    ("files on a node question", {"ask": "node", "node": "service-1", "files": [VALUE]}, "wrong_field", "files"),
    ("change_kind on a working-tree question", {"ask": "working_tree", "change_kind": VALUE}, "wrong_field", "change_kind"),
    ("node on a pull-request question", {"ask": "pull_request", "node": VALUE}, "wrong_field", "node"),
    ("base on a working-tree question", {"ask": "working_tree", "base": VALUE}, "wrong_field", "base"),
    ("head on a node question", {"ask": "node", "node": "service-1", "head": VALUE}, "wrong_field", "head"),
    ("repo on a files question", {"ask": "files", "files": ["a.py"], "repo": VALUE}, "wrong_field", "repo"),
    ("a node that is a number", {"ask": "node", "node": 5}, "bad_value", "node"),
    ("a node that is empty", {"ask": "node", "node": ""}, "bad_value", "node"),
    ("a node of 201 characters", {"ask": "node", "node": "z" * 201}, "bad_value", "node"),
    ("files that is a text", {"ask": "files", "files": VALUE}, "bad_value", "files"),
    ("files that is empty", {"ask": "files", "files": []}, "bad_value", "files"),
    ("a file that is a number", {"ask": "files", "files": [5]}, "bad_value", "files"),
    ("a pair with no path", {"ask": "files", "files": [{"repo": VALUE}]}, "bad_value", "files"),
    ("a pair with a third key", {"ask": "files", "files": [{"repo": "r", "path": "p", "line": VALUE}]}, "bad_value", "files"),
    ("since that is a number", {"ask": "working_tree", "since": 5}, "bad_value", "since"),
    ("a base that is a list", {"ask": "pull_request", "base": [VALUE]}, "bad_value", "base"),
    ("brief that is a text", {"ask": "working_tree", "brief": VALUE}, "bad_value", "brief"),
    ("change_kind that is a number", {"ask": "node", "node": "service-1", "change_kind": 5}, "bad_value", "change_kind"),
]


@pytest.mark.parametrize(("given", "reason", "key"), [w[1:] for w in WRONG], ids=[w[0] for w in WRONG])
def test_f6_8_a_wrong_input_is_a_bad_request_that_never_reaches_f7(
    box: Box, given: dict[str, Any], reason: str, key: str
) -> None:
    box.setup()
    made = box.ask_one(given)
    doc = made.doc
    assert made.is_error is True
    assert tuple(doc) == KEYS
    assert doc["schema"] == DOCUMENT_SCHEMA
    assert doc["result"] == "bad_request"
    assert tuple(doc["refusal"]) == REFUSAL_KEYS
    assert doc["refusal"]["error"] == "bad_request"
    assert doc["refusal"]["reason"] == reason
    assert doc["refusal"]["library"] is None
    sentence = doc["refusal"]["sentence"]
    assert key in sentence
    assert VALUE not in made.text
    assert "z" * 201 not in made.text
    assert doc["answer"] is None and doc["lists"] is None and doc["downstream"] is None
    assert doc["ran"] is None and doc["trimmed"] is None
    assert made.structured == doc
    assert box.calls("answer") == []


def test_f6_8_a_right_input_after_a_wrong_one_is_answered(box: Box) -> None:
    """A bad request is for the agent to fix and ask again, in the same session."""
    box.setup()
    wrong, right = box.ask({"ask": "node"}, {"ask": "node", "node": "service-1"})
    assert wrong.doc["result"] == "bad_request" and wrong.is_error is True
    assert right.doc["result"] == "answered" and right.is_error is False
    assert len(box.calls("answer")) == 1


# --- F6.9 -----------------------------------------------------------------------------------------

NOTHING = {"node": None, "change_kind": None, "files": [], "since": None, "base": None,
           "head": None, "repo": None}

ASKED = [
    (
        {"ask": "node", "node": "Pricing Service"},
        {**NOTHING, "ask": "node", "node": "Pricing Service"},
    ),
    (
        {"ask": "node", "node": "gpt-4.1-mini", "change_kind": "model"},
        {**NOTHING, "ask": "node", "node": "gpt-4.1-mini", "change_kind": "model"},
    ),
    (
        {"ask": "files", "files": ["/abs/a.py", {"repo": "pricing-service", "path": "app/x.py"}]},
        {**NOTHING, "ask": "files", "files": ["/abs/a.py", ["pricing-service", "app/x.py"]]},
    ),
    (
        {"ask": "working_tree"},
        {**NOTHING, "ask": "working_tree"},
    ),
    (
        {"ask": "working_tree", "since": "abc1234"},
        {**NOTHING, "ask": "working_tree", "since": "abc1234"},
    ),
    (
        {"ask": "pull_request"},
        {**NOTHING, "ask": "pull_request"},
    ),
    (
        {"ask": "pull_request", "base": "main", "head": "topic", "repo": "pricing-service"},
        {**NOTHING, "ask": "pull_request", "base": "main", "head": "topic", "repo": "pricing-service"},
    ),
]


@pytest.mark.parametrize("brief", [None, True, False])
@pytest.mark.parametrize(("given", "question"), ASKED, ids=[a[0]["ask"] + str(i) for i, a in enumerate(ASKED)])
def test_f6_9_each_ask_reaches_f7_as_its_question_with_brief_removed(
    box: Box, given: dict[str, Any], question: dict[str, Any], brief: bool | None
) -> None:
    box.setup()
    before = datetime.now(UTC)
    box.ask_one(given if brief is None else {**given, "brief": brief})
    after = datetime.now(UTC)
    (made,) = box.calls("answer")
    # The stand-in's Question takes the downstream layer's eight fields and no other, so a `brief`
    # handed on would not have got this far.
    assert made["question"] == question
    assert os.path.isabs(made["project"])
    assert Path(made["project"]).resolve() == box.project
    assert made["now"]["utc"] is True
    now = datetime.fromisoformat(made["now"]["time"])
    assert before - timedelta(seconds=1) <= now <= after + timedelta(seconds=1)


def test_f6_9_a_node_name_reaches_f7_as_given(box: Box) -> None:
    box.setup()
    name = "  Pricing  SERVICEé "
    box.ask_one({"ask": "node", "node": name})
    (made,) = box.calls("answer")
    assert made["question"]["node"] == name


def test_f6_9_one_call_asks_f7_one_question(box: Box) -> None:
    box.setup()
    box.ask({"ask": "working_tree"}, {"ask": "files", "files": ["a.py"]})
    assert [made["question"]["ask"] for made in box.calls("answer")] == ["working_tree", "files"]
