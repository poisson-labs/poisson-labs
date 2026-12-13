"""The open harness's loader and a scenario's own files.

`poisson.setup/2` takes an optional `files` key on each `[[scenarios]]` table: a list of glob
patterns relative to the setup file's folder. It is additive, with no schema bump. The loader takes
the key in that shape and refuses it in any other, in its own words, naming the table and the key.

Only `setup.load_setup` is held, as in `test_f11_harness.py`; what the loaded `Setup` keeps of the
patterns is the build's own.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import f11_support as s
import f11_system as system

pytestmark = pytest.mark.unit

IDS = system.SCENARIOS[:3]
#: Lists of patterns the key takes: a path, several, `*` within a segment, `**` across segments.
TAKEN = {
    "one-path": ["scenarios/refunds.toml"],
    "two-paths": ["scenarios/refunds.toml", "scenarios/orders.toml"],
    "a-star": ["scenarios/*.toml"],
    "two-stars": ["scenarios/**/*.toml"],
    "mixed": ["scenarios/refunds.toml", "evals/**/*.jsonl", "cases/*.yaml"],
}
#: Any other shape, as TOML writes it.
OTHER_SHAPES = {
    "a-string": '"scenarios/refunds.toml"',
    "a-number": "3",
    "true": "true",
    "a-table": '{ path = "scenarios/refunds.toml" }',
    "numbers": "[1, 2]",
    "a-string-and-a-number": '["scenarios/refunds.toml", 3]',
    "a-list-of-lists": '[["scenarios/refunds.toml"]]',
    "a-list-of-tables": '[{ path = "scenarios/refunds.toml" }]',
}


def _load(path: Path, folder: Path) -> Any:
    return s.lab(f"{s.HARNESS}.setup").load_setup(path, repo=folder)


def _file(tmp_path: Path, name: str, **options: Any) -> Path:
    file = tmp_path / name / "poisson.toml"
    file.parent.mkdir()
    file.write_text(system.setup_text(provider="http://127.0.0.1:9", orders="http://localhost:9", **options), encoding="utf-8")
    return file


def _rows(files: dict[str, list[str]], **more: Any) -> list[dict[str, Any]]:
    return [{"id": one, "input": system.INPUTS[one], **more, **({"files": files[one]} if one in files else {})} for one in IDS]


def _said(loaded: Any) -> list[tuple[str, Any]]:
    return [(card.id, card.input) for card in loaded.scenarios]


def _folder(tmp_path: Path) -> Path:
    folder = tmp_path / "repo"
    folder.mkdir()
    return folder


# ---------------------------------------------------------------- the key is taken

@pytest.mark.parametrize("patterns", list(TAKEN.values()), ids=list(TAKEN))
def test_the_loader_takes_files_on_a_scenarios_table(tmp_path: Path, patterns: list[str]) -> None:
    """A `[[scenarios]]` table may carry `files`, a list of glob patterns. The file
    loads, on one scenario and on every scenario, and its scenarios are the ones it had."""
    folder = _folder(tmp_path)
    plain = _load(_file(tmp_path, "plain", scenarios=_rows({})), folder)
    one = _file(tmp_path, "one", scenarios=_rows({IDS[1]: patterns}))
    assert "\nfiles = [" in one.read_text(encoding="utf-8"), "the test's file holds no files key"
    assert _said(_load(one, folder)) == _said(plain)
    every = _load(_file(tmp_path, "every", scenarios=_rows({one: patterns for one in IDS})), folder)
    assert _said(every) == _said(plain)


def test_the_key_is_additive_everything_else_loads_as_it_did(tmp_path: Path) -> None:
    """Additive, no schema bump: the file is still `poisson.setup/2`, and what it says of the
    entry, the model, the hosts, the outcomes, the rules, the axes and the sweep is what the same
    file says without the key."""
    folder = _folder(tmp_path)
    plain = _load(_file(tmp_path, "plain", scenarios=_rows({})), folder)
    file = _file(tmp_path, "with", scenarios=_rows({IDS[0]: ["scenarios/refunds.toml"], IDS[2]: ["scenarios/*.toml"]}))
    assert file.read_text(encoding="utf-8").count('schema = "poisson.setup/2"') == 1
    loaded = _load(file, folder)
    for part in ("system", "entry", "conversation", "model", "capture", "hosts", "outcomes", "rules", "env", "pin", "axes"):
        assert getattr(loaded, part) == getattr(plain, part), f"`files` on a scenario changed {part}"
    assert _said(loaded) == _said(plain)


def test_the_loader_takes_files_on_a_conversations_scenarios(tmp_path: Path) -> None:
    """The key is not a call's or a conversation's alone: a conversation entry's scenarios, with
    their persona and goal, carry it too."""
    folder = _folder(tmp_path)
    how = {"conversation": {"turn_target": "agent.app:turn", "horizon": 2, "simuser_model": system.CUSTOMER_MODEL},
           "t_unit": "turns", "horizon": 2}
    more = {"persona": "In a hurry.", "goal": "Get help."}
    plain = _load(_file(tmp_path, "plain", scenarios=_rows({}, **more), **how), folder)
    loaded = _load(_file(tmp_path, "with", scenarios=_rows({one: ["scenarios/*.toml"] for one in IDS}, **more), **how), folder)
    assert _said(loaded) == _said(plain)
    assert [(card.persona, card.goal) for card in loaded.scenarios] == [(card.persona, card.goal) for card in plain.scenarios]


# ---------------------------------------------------------------- any other shape is refused

@pytest.mark.parametrize("written", list(OTHER_SHAPES.values()), ids=list(OTHER_SHAPES))
@pytest.mark.parametrize("where", [0, 2], ids=["first-scenario", "a-later-scenario"])
def test_files_in_any_other_shape_is_refused_naming_the_table_and_the_key(tmp_path: Path, written: str, where: int) -> None:
    """`files` is a list of patterns, each a string. Anything else is refused as the loader
    refuses any key: one line naming `scenarios` and `files`, and not the
    folder the file is in."""
    folder = _folder(tmp_path)
    file = _file(tmp_path, "refused", scenarios=_rows({}))
    text = file.read_text(encoding="utf-8")
    head = f'[[scenarios]]\nid = "{IDS[where]}"\n'
    assert text.count(head) == 1
    file.write_text(text.replace(head, head + f"files = {written}\n", 1), encoding="utf-8")
    setup = s.lab(f"{s.HARNESS}.setup")
    with pytest.raises(setup.SetupError) as refused:
        _load(file, folder)
    said = str(refused.value)
    assert "scenarios" in said and "files" in said, said
    assert "\n" not in said.strip() and str(tmp_path) not in said, said


def test_the_older_form_a_scenarios_table_holding_files_is_still_refused(tmp_path: Path) -> None:
    """The older form, `[scenarios] files = [...]` with no
    `[[scenarios]]` table, is not a setup the loader takes: a file has scenarios, each a table."""
    folder = _folder(tmp_path)
    file = _file(tmp_path, "older", drop=("scenarios",), extra='\n[scenarios]\nfiles = ["scenarios/refunds.toml"]\n')
    setup = s.lab(f"{s.HARNESS}.setup")
    with pytest.raises(setup.SetupError) as refused:
        _load(file, folder)
    assert "scenarios" in str(refused.value), str(refused.value)


def test_files_is_a_scenarios_key_and_no_other_tables(tmp_path: Path) -> None:
    """The key is each scenario's: `files` on `[entry]` or at the top is refused as any unknown
    name is."""
    folder = _folder(tmp_path)
    setup = s.lab(f"{s.HARNESS}.setup")
    file = _file(tmp_path, "entry", scenarios=_rows({}))
    text = file.read_text(encoding="utf-8")
    assert text.count("[entry]\n") == 1
    file.write_text(text.replace("[entry]\n", '[entry]\nfiles = ["scenarios/refunds.toml"]\n', 1), encoding="utf-8")
    with pytest.raises(setup.SetupError) as refused:
        _load(file, folder)
    assert "entry" in str(refused.value) and "files" in str(refused.value), str(refused.value)
    top = _file(tmp_path, "top", scenarios=_rows({}), extra='files = ["scenarios/refunds.toml"]\n', reverse=True)
    with pytest.raises(setup.SetupError) as refused:
        _load(top, folder)
    assert "files" in str(refused.value), str(refused.value)
