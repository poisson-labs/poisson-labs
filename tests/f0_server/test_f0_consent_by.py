"""The name on a consent line, `by`: how long a name the send setting takes, and a change of the
setting made with no name. And the lines of the consent file that are nearly the format's."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from f0_support import Lab, q

KEYS = {"schema", "install", "system_ids", "switch", "value", "at", "format", "by"}


def consent_file(folder: Path) -> Path:
    return folder / ".poisson" / "lab" / "consent.jsonl"


def put_send(lab: Lab, on: bool, **by: Any) -> Any:
    return lab.api.put(f"/systems/{lab.s}/send", {"send": on, "tool_names": "clear", "key_env": None, **by})


def consent_of(lab: Lab) -> list[dict]:
    return lab.api.get(f"/results/{q(lab.captured)}/preview").must_be(200).json["consent"]


def test_a_name_over_two_hundred_characters_is_refused_and_nothing_is_written(lab: Lab) -> None:
    """A change of the send setting whose `by` is over 200 characters answers 400 `bad_value`: the
    setup file, the setting and the consent file stay as they were."""
    setup, file = lab.folder / "poisson.toml", consent_file(lab.folder)
    before, was = setup.read_bytes(), lab.api.get(f"/systems/{lab.s}/send").must_be(200).json
    lines = file.read_bytes() if file.is_file() else None
    put_send(lab, not was["send"], by="b" * 201).must_be_error(400, "bad_request", "bad_value")
    assert setup.read_bytes() == before
    assert (file.read_bytes() if file.is_file() else None) == lines
    assert lab.api.get(f"/systems/{lab.s}/send").must_be(200).json == was


def test_a_name_of_two_hundred_characters_is_taken_and_is_in_the_record(lab: Lab) -> None:
    """A name of exactly 200 characters is taken, counted in characters and not in bytes, and the line
    it is written on is in the system's records."""
    longest = "\u00e9" * 200
    put_send(lab, True, by=longest).must_be(200)
    assert [line["by"] for line in consent_of(lab)] == [longest]


@pytest.mark.parametrize("by", [{}, {"by": None}, {"by": ""}], ids=["left out", "null", "empty"])
def test_a_change_made_with_no_name_is_a_line_the_record_holds(lab: Lab, by: dict) -> None:
    """A change of the setting with no name is written with `by: null`, and that line is in the
    system's records with the format's eight keys."""
    put_send(lab, True, **by).must_be(200)
    (line,) = consent_of(lab)
    assert set(line) == KEYS and line["by"] is None
    assert line == json.loads(consent_file(lab.folder).read_text(encoding="utf-8"))


@pytest.mark.parametrize("what", ["nested too deep to read", "a time written another way", "a line end in the install"])
def test_a_line_that_is_nearly_the_formats_is_in_no_record(lab: Lab, what: str) -> None:
    """A line no reader can take whole, one whose time is not written as the contract writes one, and one
    whose install id ends in a line end are each in no record, and the record is still answered with
    the good line beside them."""
    put_send(lab, True, by="A. Tester").must_be(200)
    file = consent_file(lab.folder)
    good = json.loads(file.read_text(encoding="utf-8"))
    wrong = {"nested too deep to read": "[" * 100_000, "a time written another way": json.dumps({**good, "at": "2026-11-16 12:00:00+00:00"}),
             "a line end in the install": json.dumps({**good, "install": good["install"] + "\n"})}[what]
    file.write_text(wrong + "\n" + json.dumps(good) + "\n", encoding="utf-8")
    assert consent_of(lab) == [good]


def test_the_format_says_what_a_consent_lines_name_is(lab: Lab) -> None:
    """The published format's row for `consent` names the eight keys, and says that `by` is 200
    characters at most, or null when no name was given."""
    text = lab.api.get("/results/format").must_be(200).raw.decode("utf-8")
    (row,) = [line for line in text.splitlines() if line.startswith("| `consent` |")]
    assert all(f"`{key}`" in row for key in KEYS), row
    said = row.rpartition("`by`")[2]
    assert "200 characters" in said and "null" in said, row
