"""The loader and a scenario's `files` patterns: there are no exclusions.

A pattern that starts with `!` is not a pattern the key takes. The loader refuses the file in
its own words, one line naming the table and the key, as it refuses any key it cannot use, and
it takes every other form of pattern as text without opening a file.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import f11_support as s
from test_f11_scenario_files import IDS, _file, _folder, _load, _rows, _said

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("patterns", [["!scenarios/refunds.toml"], ["scenarios/*.toml", "!scenarios/notes.toml"], ["!"]],
                         ids=["an-exclusion", "after-a-pattern", "the-mark-alone"])
@pytest.mark.parametrize("where", [0, 2], ids=["first-scenario", "a-later-scenario"])
def test_a_pattern_that_starts_with_an_exclamation_mark_is_refused_naming_the_table_and_the_key(tmp_path: Path, patterns: list[str],
                                                                                                where: int) -> None:
    folder = _folder(tmp_path)
    file = _file(tmp_path, "refused", scenarios=_rows({IDS[where]: patterns}))
    setup = s.lab(f"{s.HARNESS}.setup")
    with pytest.raises(setup.SetupError) as refused:
        _load(file, folder)
    said = str(refused.value)
    assert "scenarios" in said and "files" in said and "!" in said, said
    assert "\n" not in said.strip() and str(tmp_path) not in said, said
    for pattern in patterns:
        if len(pattern) > 1:
            assert pattern not in said, said


@pytest.mark.parametrize("patterns", [["refunds.toml"], ["scenarios/order?.toml"], ["scenarios/[a-o]*.toml"], ["scenarios/"],
                                      ["a!b.toml", "scenarios/!.toml"]],
                         ids=["no-slash", "one-character", "a-class", "a-folder", "a-mark-that-does-not-start-it"])
def test_every_other_form_of_pattern_is_taken_as_text(tmp_path: Path, patterns: list[str]) -> None:
    folder = _folder(tmp_path)
    plain = _load(_file(tmp_path, "plain", scenarios=_rows({})), folder)
    loaded = _load(_file(tmp_path, "with", scenarios=_rows({one: patterns for one in IDS})), folder)
    assert _said(loaded) == _said(plain)
    assert not any(folder.iterdir()), "the loader wrote into the code folder"
