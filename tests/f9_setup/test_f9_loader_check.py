"""The setup check (O10) holds a file to the loader a run uses.

A file that passes the check loads for a run. Two things a person or a plan supplies may still be
missing and pass: the cap, which a person types, and a conversation scenario's persona and goal.
Everything else the loader refuses is a problem at its line: the key's line, else its table's
header (a row's own header for a row of `[[...]]`), else no line; and no value from the file is
repeated in the sentence. A problem the check already gives at the same line and key is not given
twice.

The loader refuses an unknown top-level table and an unknown key in a table it reads; tables the
lab's other parts read (`depends`, `agent`, `cloud`) are let through. A proposal in which the reader
found no entry kind or no scenario is refused by the loader at the check.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

import f9_repos as repos
import f9_support as s


def _check(lab: Any, name: str, text: str) -> list[dict[str, Any]]:
    return lab.api.post("/setup/check", {"system": name, "text": text}).must_be(200).json["problems"]


def _clean(lab: Any, tmp_path: Path, kind: str = "chat") -> tuple[str, str]:
    repo = repos.BUILDERS[kind](tmp_path / repos.SYSTEM)
    name = lab.register(repo.folder)["name"]
    return name, s.accepted_text(s.propose(repo.folder))


def _line(text: str, needle: str) -> int:
    return next(n for n, line in enumerate(text.splitlines(), start=1) if line.strip() == needle)


def _without_table(text: str, header: str) -> str:
    """The text with one table (its header and its lines up to the next header) taken out."""
    out, skipping = [], False
    for line in text.splitlines(keepends=True):
        if s.HEADER.match(line):
            skipping = line.strip() == header
        if not skipping:
            out.append(line)
    return "".join(out)


# --- the file that loads -----------------------------------------------------------------------------


@pytest.mark.parametrize("kind", ["chat", "agents", "anthropic"])
def test_a_file_that_loads_passes(served, tmp_path: Path, kind: str) -> None:
    lab = served()
    name, text = _clean(lab, tmp_path, kind)
    assert _check(lab, name, text) == []


def test_an_empty_cap_still_passes(served, tmp_path: Path) -> None:
    """The cap is typed by a person: a proposal with its cap empty passes, as the demo's file does."""
    lab = served()
    repo = repos.chat(tmp_path / repos.SYSTEM)
    name = lab.register(repo.folder)["name"]
    proposal = s.propose(repo.folder)
    assert _check(lab, name, s.unmarked(proposal["text"])) == []
    no_cap = _without_table(s.accepted_text(proposal), "[cap]")
    assert "[cap]" not in no_cap
    assert _check(lab, name, no_cap) == [], "a file with no [cap] reads as an empty cap"


def test_a_conversation_scenario_without_persona_or_goal_still_passes(served, tmp_path: Path) -> None:
    lab = served()
    repo = repos.with_customer(tmp_path / repos.SYSTEM, fixed_address=False)
    name = lab.register(repo.folder)["name"]
    text = s.accepted_text(s.propose(repo.folder))
    stripped = "".join(line for line in text.splitlines(keepends=True)
                       if not re.match(r"\s*(persona|goal)\s*=", line))
    assert _check(lab, name, stripped) == []


# --- what the loader refuses ------------------------------------------------------------------------


@pytest.mark.parametrize("table", ["[capture]", "[sweep]", "[outcomes]"])
def test_a_missing_table_is_a_problem(served, tmp_path: Path, table: str) -> None:
    lab = served()
    name, text = _clean(lab, tmp_path)
    assert table in text
    problems = _check(lab, name, _without_table(text, table))
    key = table.strip("[]")
    mine = [p for p in problems if p["key"] == key]
    assert len(mine) == 1, problems
    assert mine[0]["line"] is None and mine[0]["sentence"].endswith(".")
    assert key in mine[0]["sentence"]


def test_a_rule_of_an_unknown_kind_is_a_problem_at_its_row_and_the_value_is_not_repeated(served, tmp_path: Path) -> None:
    lab = served()
    name, text = _clean(lab, tmp_path)
    when = re.search(r'^when\s*=\s*"([^"]+)"', text, re.M)
    assert when, "the proposal has a rule with a when"
    planted = "result_nonempty_zz"
    bad = text.replace(when.group(0), f'when = "{planted}"', 1)
    problems = _check(lab, name, bad)
    assert problems, "the loader refuses a rule kind it does not know"
    at = _line(bad, f'when = "{planted}"')
    mine = [p for p in problems if p["line"] is not None and p["key"].startswith("rule")]
    assert mine and mine[0]["line"] in (at, _rule_header_above(bad, at)), problems
    for problem in problems:
        assert planted not in json.dumps(problem, ensure_ascii=False), problem


def _rule_header_above(text: str, at: int) -> int:
    lines = text.splitlines()
    return max(n for n in range(1, at + 1) if lines[n - 1].strip() == "[[rule]]")


def test_a_value_of_the_wrong_type_is_a_problem_at_its_line(served, tmp_path: Path) -> None:
    lab = served()
    name, text = _clean(lab, tmp_path)
    replicates = re.search(r"^replicates\s*=.*$", text, re.M)
    assert replicates
    bad = text.replace(replicates.group(0), 'replicates = "many-of-them"', 1)
    problems = _check(lab, name, bad)
    at = _line(bad, 'replicates = "many-of-them"')
    mine = [p for p in problems if p["key"] == "sweep.replicates"]
    assert len(mine) == 1 and mine[0]["line"] == at, problems
    assert "many-of-them" not in mine[0]["sentence"]


def test_a_problem_already_given_at_the_line_and_key_is_not_given_twice(served, tmp_path: Path) -> None:
    lab = served()
    name, text = _clean(lab, tmp_path)
    lines = text.splitlines(keepends=True)
    at = next(i for i, line in enumerate(lines) if line.strip() == "[system]")
    lines.insert(at + 1, 'note = "/Users/made-up/shop-agent/agent/app.py"\n')
    problems = _check(lab, name, "".join(lines))
    mine = [p for p in problems if p["key"] == "system.note"]
    assert len(mine) == 1 and mine[0]["line"] == at + 2, problems


# --- unknown tables and keys ------------------------------------------------------------------------


def test_an_unknown_top_level_table_is_a_problem_at_its_header(served, tmp_path: Path) -> None:
    lab = served()
    name, text = _clean(lab, tmp_path)
    bad = text + "\n[lookup]\nwhere = \"agent\"\n"
    problems = _check(lab, name, bad)
    mine = [p for p in problems if p["key"] == "lookup"]
    assert len(mine) == 1 and mine[0]["line"] == _line(bad, "[lookup]"), problems


def test_an_unknown_key_in_a_table_the_loader_reads_is_a_problem_at_its_line(served, tmp_path: Path) -> None:
    lab = served()
    name, text = _clean(lab, tmp_path)
    lines = text.splitlines(keepends=True)
    at = next(i for i, line in enumerate(lines) if line.strip() == "[model]")
    lines.insert(at + 1, "temperature = 0.5\n")
    problems = _check(lab, name, "".join(lines))
    mine = [p for p in problems if p["key"] == "model.temperature"]
    assert len(mine) == 1 and mine[0]["line"] == at + 2, problems


@pytest.mark.parametrize("table", ["depends", "agent", "cloud", "audit"])
def test_a_table_the_labs_other_parts_read_passes(served, tmp_path: Path, table: str) -> None:
    from poisson_labs.harness import setup as loader

    assert table in loader.TOP_IGNORED
    lab = served()
    name, text = _clean(lab, tmp_path)
    if f"[{table}" in text:
        assert _check(lab, name, text) == []
        return
    extra = f'\n[{table}.extra]\nkind = "service"\n'
    assert [p for p in _check(lab, name, text + extra) if p["key"].split(".")[0] == table] == []


@pytest.mark.parametrize("kind", ["chat", "agents", "anthropic", "customer", "unknown"])
def test_every_table_the_lab_writes_is_one_the_loader_takes(tmp_path: Path, kind: str) -> None:
    """Every top-level table the reader writes into a proposal is one the loader reads or lets
    through, so the lab never writes a file its own check refuses for its tables."""
    from poisson_labs.harness import setup as loader

    build = {**repos.BUILDERS, "unknown": repos.unknown,
             "customer": lambda folder: repos.with_customer(folder, fixed_address=False)}[kind]
    repo = build(tmp_path / repos.SYSTEM)
    written = set(s.toml(s.accepted_text(s.propose(repo.folder))))
    assert written and written <= set(loader.TOP_KEYS), written - set(loader.TOP_KEYS)


# --- a proposal missing a decision ------------------------------------------------------------------


@pytest.mark.parametrize("missing", ["entry kind", "scenario"])
def test_a_proposal_missing_a_decision_gets_the_loaders_problem(served, tmp_path: Path, missing: str) -> None:
    """A proposal in which the reader found no entry kind, or no scenario, does not pass: the
    check gives the loader's problem, at its line when the file has one."""
    lab = served()
    folder = tmp_path / repos.SYSTEM
    repo = repos.unknown(folder) if missing == "entry kind" else repos.chat(folder, scenarios=())
    name = lab.register(repo.folder)["name"]
    text = s.accepted_text(s.propose(repo.folder))
    problems = _check(lab, name, text)
    assert problems, f"a proposal with no {missing} passed the check"
    lines = len(text.splitlines())
    for problem in problems:
        assert isinstance(problem["key"], str) and problem["key"] and problem["sentence"].endswith(".")
        assert problem["line"] is None or 1 <= problem["line"] <= lines, problem


def test_a_proposal_with_every_decision_found_still_passes(served, tmp_path: Path) -> None:
    lab = served()
    name, text = _clean(lab, tmp_path, "agents")
    assert _check(lab, name, text) == []


def test_a_value_is_blanked_only_as_a_whole_word_never_inside_the_loaders_names(served, tmp_path: Path) -> None:
    """A file's value that is also part of one of the loader's names (`tools` in
    `forbidden_tools`) is not cut out of that name: only a whole word is replaced."""
    lab = served()
    name, text = _clean(lab, tmp_path)
    at = text.index("[[scenarios]]")
    bad = text[:at] + '[[scenarios]]\nname = "no-id"\ninput = "hello there"\n\n' + text[at:]
    assert "tools" in json.dumps(s.toml(bad)), "the file holds the word tools"
    problems = _check(lab, name, bad)
    mine = [p for p in problems if p["key"] == "scenarios.name"]
    assert len(mine) == 1, problems
    assert "forbidden_tools" in mine[0]["sentence"], mine[0]["sentence"]
    assert not re.search(r"[A-Za-z0-9_]the value at this line|the value at this line[A-Za-z0-9_]", mine[0]["sentence"])
    assert "no-id" not in mine[0]["sentence"]
