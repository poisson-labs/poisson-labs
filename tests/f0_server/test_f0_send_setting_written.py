"""The send setting is written into the setup file as the file stands, whichever of TOML's forms it uses: the three
keys then read as asked for and everything else reads as it did, or nothing is written and the answer says so."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Any

import pytest

from f0_support import Lab

SETTING = {"send": True, "tool_names": "clear", "key_env": None}

#: Forms of these keys that a line under `[cloud]` cannot be written beside.
NOT_PLACED = {
    "an inline table": 'cloud = { send = false, tool_names = "clear" }\n',
    "dotted keys": 'cloud.send = false\ncloud.tool_names = "clear"\n',
    "a quoted table": '["cloud"]\nsend = false\n',
    "a quoted key": '[cloud]\n"send" = false\n',
}
#: Forms that hold the words and are no setting: they stay as they are.
PLACED = {
    "a comment that shows the table": "# [cloud]\n# send = false\n",
    "a table with a note beside it": "[cloud] # ours\nsend = false # until May\n",
    "no table": "",
}


def put(lab: Lab, **changed: Any) -> Any:
    return lab.api.put(f"/systems/{lab.s}/send", {**SETTING, "by": "Sam Tester", **changed})


def with_cloud(lab: Lab, text: str) -> Path:
    """The setup file with `[cloud]` written this way, accepted as it is."""
    file = lab.folder / "poisson.toml"
    held = re.sub(r"(?ms)^\[cloud\]\n.*?(?=^\[|\Z)", "", file.read_text(encoding="utf-8"))
    assert "cloud" not in tomllib.loads(held)
    # Before the first table, where a dotted key or an inline table is the file's own and not another table's.
    first = held.index("[system]")
    new = held[:first] + text + held[first:] if text.startswith("cloud") else held.rstrip("\n") + "\n\n" + text
    tomllib.loads(new)
    lab.api.put(f"/systems/{lab.s}/setup", {"text": new}).must_be(200)
    return file


@pytest.mark.parametrize("form", sorted(NOT_PLACED))
def test_a_setting_that_cannot_be_placed_is_refused_and_nothing_is_written(lab: Lab, form: str) -> None:
    file = with_cloud(lab, NOT_PLACED[form])
    consent = lab.folder / ".poisson" / "lab" / "consent.jsonl"
    before, lines = file.read_bytes(), consent.read_bytes() if consent.is_file() else None
    was = lab.api.get(f"/systems/{lab.s}/send").must_be(200).json
    reply = put(lab)
    reply.must_be_error(409, "refused", "not_placed")
    assert "nothing was written" in reply.json["sentence"]
    assert file.read_bytes() == before and (consent.read_bytes() if consent.is_file() else None) == lines
    assert lab.api.get(f"/systems/{lab.s}/send").must_be(200).json == was


@pytest.mark.parametrize("form", sorted(PLACED))
def test_a_setting_that_is_placed_moves_nothing_else(lab: Lab, form: str) -> None:
    file = with_cloud(lab, PLACED[form])
    before = tomllib.loads(file.read_text(encoding="utf-8"))
    put(lab).must_be(200)
    after = tomllib.loads(file.read_text(encoding="utf-8"))
    assert after.pop("cloud") == {"send": True, "tool_names": "clear"}
    before.pop("cloud", None)
    assert after == before
    assert lab.api.get(f"/systems/{lab.s}/send").must_be(200).json["send"] is True


def test_a_body_that_says_nothing_of_names_leaves_them_as_the_file_has_them(lab: Lab) -> None:
    file = with_cloud(lab, '[cloud]\nsend = false\ntool_names = "keyed" # agreed\nkey_env = "DESK_KEY"\n')
    before = file.read_text(encoding="utf-8")
    reply = lab.api.put(f"/systems/{lab.s}/send", {"send": True, "by": "Sam Tester"}).must_be(200)
    assert {key: reply.json[key] for key in SETTING} == {"send": True, "tool_names": "keyed", "key_env": "DESK_KEY"}
    assert file.read_text(encoding="utf-8") == before.replace("send = false", "send = true")
    lab.api.put(f"/systems/{lab.s}/send", {"send": True, "key_env": "DESK_KEY"}).must_be_error(400, "bad_request", "missing_field")
