"""What a record's `consent` holds: the lines of the system's consent file that are exactly the
format's, and no other."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from f0_support import Lab, holds, q

KEYS = ["schema", "install", "system_ids", "switch", "value", "at", "format", "by"]
MARK = "planted-consent-mark"


def consent_file(folder: Path) -> Path:
    return folder / ".poisson" / "lab" / "consent.jsonl"


def set_send(lab: Lab, on: bool, by: str) -> None:
    lab.api.put(f"/systems/{lab.s}/send", {"send": on, "tool_names": "clear", "key_env": None, "by": by}).must_be(200)


def of_record(lab: Lab) -> Any:
    return lab.api.get(f"/results/{q(lab.captured)}/preview").must_be(200)


@pytest.fixture
def agreed(lab: Lab) -> tuple[Lab, dict]:
    """A lab whose consent file holds one line, the server's own."""
    set_send(lab, True, "A. Tester")
    (line,) = [json.loads(one) for one in consent_file(lab.folder).read_text(encoding="utf-8").splitlines()]
    assert list(line) == KEYS
    assert of_record(lab).json["consent"] == [line]
    return lab, line


#: One change each to a good line: every way a line can be other than the format's eight keys.
WRONG: dict[str, Any] = {
    "a ninth key": lambda line: {**line, "note": MARK},
    "a ninth key that holds a document": lambda line: {**line, "extra": {"text": MARK}},
    "a key left out": lambda line: {k: v for k, v in line.items() if k != "format"},
    "install is a number": lambda line: {**line, "install": 7},
    "install is no id": lambda line: {**line, "install": MARK},
    "system_ids is a text": lambda line: {**line, "system_ids": MARK},
    "system_ids holds a document": lambda line: {**line, "system_ids": [{"text": MARK}]},
    "system_ids holds a name over 200": lambda line: {**line, "system_ids": ["s" * 201]},
    "switch is not send": lambda line: {**line, "switch": MARK},
    "switch is a document": lambda line: {**line, "switch": {"text": MARK}},
    "value is a text": lambda line: {**line, "value": MARK},
    "value is a number": lambda line: {**line, "value": 1},
    "at is a document": lambda line: {**line, "at": {"text": MARK}},
    "at is no time": lambda line: {**line, "at": MARK},
    "format is a list": lambda line: {**line, "format": [MARK]},
    "format is another text": lambda line: {**line, "format": MARK},
    "by is a document": lambda line: {**line, "by": {"name": MARK}},
    "by is over 200": lambda line: {**line, "by": "b" * 201},
    "schema is another": lambda line: {**line, "schema": f"poisson.consent/1 {MARK}"},
}


@pytest.mark.parametrize("what", list(WRONG))
def test_f3_50_a_line_that_is_not_the_eight_keys_is_in_no_record(agreed: tuple[Lab, dict], what: str) -> None:
    """F3.50: a line of the consent file that is not exactly the eight keys, each of its type, is in no
    record; the good line before it and the good line after it are."""
    lab, line = agreed
    file = consent_file(lab.folder)
    after = {**line, "value": False, "by": "Alex Other"}
    file.write_text("".join(json.dumps(one) + "\n" for one in (line, WRONG[what](line), after)), encoding="utf-8")
    for record in (lab.captured, lab.fx.baseline["name"], lab.swap["name"]):
        reply = lab.api.get(f"/results/{q(record)}/preview").must_be(200)
        assert reply.json["consent"] == [line, after], f"{record}: {reply.json['consent']}"
        assert not holds(reply.raw, MARK)


def test_f3_50_a_name_of_two_hundred_characters_is_held(agreed: tuple[Lab, dict]) -> None:
    """F3.50: `by` and a system's id of 200 characters are held, each as it was written."""
    lab, line = agreed
    longest = {**line, "by": "b" * 200, "system_ids": ["s" * 200]}
    consent_file(lab.folder).write_text(json.dumps(line) + "\n" + json.dumps(longest) + "\n", encoding="utf-8")
    assert of_record(lab).json["consent"] == [line, longest]


def test_f3_50_a_change_of_send_beside_a_line_left_out_is_held(agreed: tuple[Lab, dict]) -> None:
    """F3.50: with such a line in the file, a later change of `send` is written and is in the record, with
    exactly the eight keys, and the line is still in no record."""
    lab, line = agreed
    file = consent_file(lab.folder)
    file.write_text(json.dumps(line) + "\n" + json.dumps({**line, "note": MARK}) + "\n", encoding="utf-8")
    set_send(lab, False, "Alex Other")
    held = of_record(lab)
    assert [one["by"] for one in held.json["consent"]] == ["A. Tester", "Alex Other"]
    assert all(set(one) == set(KEYS) for one in held.json["consent"]) and not holds(held.raw, MARK)
