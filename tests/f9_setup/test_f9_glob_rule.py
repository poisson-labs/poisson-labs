"""One rule for a scenario's `files` patterns, wherever they are read.

Every pattern is matched whole against a file's path from the setup file's folder:

    a pattern with no `/`   matches in that folder only, never further down
    `*`                     any run of characters inside one path segment
    `**`                    any number of segments, none too
    `?`                     one character, never a `/`
    `[...]`                 one character of the class, never a `/`
    a pattern ending in `/` everything under that folder
    a pattern starting `!`  is not a pattern: the setup's check says so, in a plain sentence

The first half holds the rule itself, on paths alone. The second holds the setup's check to it:
a pattern that matches no file of the folder is one problem, and an exclusion is one problem
with its own sentence, the pattern never repeated, and such a file is not accepted.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import f9_repos as repos
import f9_support as s
from test_f9_scenario_files import CASES, KEY, NO_MATCH, _base, _checked, files_line, with_files

RULE = "poisson_labs.scenario_files"

#: pattern -> the paths it matches, and the paths it does not.
TABLE: dict[str, tuple[list[str], list[str]]] = {
    "scenarios/refunds.toml": (["scenarios/refunds.toml"],
                               ["scenarios/refunds.toml.bak", "old/scenarios/refunds.toml", "scenarios/Refunds.toml", "refunds.toml"]),
    # no `/`: the setup file's folder only
    "refunds.toml": (["refunds.toml"], ["scenarios/refunds.toml", "a/b/refunds.toml"]),
    "*.toml": (["refunds.toml", "poisson.toml", ".toml"], ["scenarios/refunds.toml", "a/b/c.toml", "refunds.tomls"]),
    # `*` stays inside one segment
    "scenarios/*.toml": (["scenarios/refunds.toml", "scenarios/.toml"],
                         ["scenarios/deep/refunds.toml", "scenarios/refunds.md", "refunds.toml", "x/scenarios/refunds.toml"]),
    "*/cases.jsonl": (["scenarios/cases.jsonl"], ["cases.jsonl", "a/b/cases.jsonl"]),
    "scenarios/re*s.toml": (["scenarios/refunds.toml", "scenarios/res.toml"], ["scenarios/re/s.toml"]),
    # `**`: any number of segments
    "scenarios/**/*.toml": (["scenarios/a.toml", "scenarios/deep/a.toml", "scenarios/deep/deeper/a.toml"],
                            ["a.toml", "scenarios/a.md", "other/scenarios/a.toml"]),
    "**/cases.jsonl": (["cases.jsonl", "scenarios/cases.jsonl", "a/b/cases.jsonl"], ["a/b/cases.jsonl.bak", "a/mycases.jsonl"]),
    "scenarios/**": (["scenarios/a.toml", "scenarios/deep/a.md"], ["scenario/a.toml", "a.toml", "scenarios"]),
    "**": (["a", "a/b", "a/b/c.toml"], []),
    # `?`: exactly one character, never a `/`
    "scenarios/order?.toml": (["scenarios/orders.toml", "scenarios/order1.toml"],
                              ["scenarios/order.toml", "scenarios/orderss.toml", "scenarios/order/.toml"]),
    "scenarios?orders.toml": (["scenariosXorders.toml"], ["scenarios/orders.toml"]),
    # `[...]`: one character of the class
    "scenarios/[or]*.toml": (["scenarios/orders.toml", "scenarios/refunds.toml"], ["scenarios/notes.toml", "scenarios/.toml"]),
    "scenarios/case[0-9].toml": (["scenarios/case1.toml", "scenarios/case9.toml"], ["scenarios/caseA.toml", "scenarios/case10.toml"]),
    "scenarios/[!a-m]*.toml": (["scenarios/orders.toml"], ["scenarios/address.toml", "scenarios/.toml"]),
    "scenarios[/]orders.toml": ([], ["scenarios/orders.toml"]),
    # a trailing `/`: everything under that folder
    "scenarios/": (["scenarios/a.toml", "scenarios/deep/deeper/a.md"], ["scenarios", "scenario/a.toml", "other/scenarios/a.toml"]),
    "scenarios/deep/": (["scenarios/deep/a.toml"], ["scenarios/a.toml"]),
    # an exclusion matches nothing
    "!scenarios/refunds.toml": ([], ["scenarios/refunds.toml", "!scenarios/refunds.toml", "anything"]),
    "": ([], ["", "a"]),
}


@pytest.mark.parametrize("pattern", list(TABLE))
def test_a_pattern_matches_the_paths_the_rule_gives_it_and_no_other(pattern: str) -> None:
    rule = s.lab(RULE)
    matched, unmatched = TABLE[pattern]
    for path in matched:
        assert rule.matches(pattern, path), f"{pattern!r} does not match {path!r}"
    for path in unmatched:
        assert not rule.matches(pattern, path), f"{pattern!r} matches {path!r}"


def test_a_path_outside_the_setup_files_folder_matches_no_pattern() -> None:
    """A path git gives from the checkout's top is taken from the setup file's folder first. One
    outside that folder is no path of it, so nothing matches it, `**` included."""
    rule = s.lab(RULE)
    assert rule.inside("billing/scenarios/orders.toml", "billing") == "scenarios/orders.toml"
    assert rule.inside("scenarios/orders.toml", "") == "scenarios/orders.toml"
    for outside in ("scenarios/orders.toml", "elsewhere/billing/scenarios/orders.toml", "billing-old/scenarios/orders.toml",
                    "../billing/scenarios/orders.toml"):
        assert rule.inside(outside, "billing") is None, outside
        assert not rule.is_scenario_file(["**", "scenarios/*.toml"], rule.inside(outside, "billing"))
    assert rule.is_scenario_file(["nothing.toml", "scenarios/*.toml"], "scenarios/orders.toml")
    assert not rule.is_scenario_file([], "scenarios/orders.toml")


def test_the_patterns_of_a_setup_are_each_scenarios_own_and_nothing_else() -> None:
    """Only a `[[scenarios]]` table's `files` holds patterns: not a `[scenarios]` table, and not
    a `files` that is no list of text."""
    rule = s.lab(RULE)
    assert rule.patterns({"scenarios": [{"id": "a", "files": ["x/*.toml", "y/"]}, {"id": "b"}, {"id": "c", "files": ["z"]}]}) == \
        ["x/*.toml", "y/", "z"]
    for other in ({}, None, {"scenarios": {"files": ["x"]}}, {"scenarios": [{"id": "a", "files": "x"}]},
                  {"scenarios": [{"id": "a", "files": [3, {"path": "x"}]}]}, {"files": ["x"]}):
        assert rule.patterns(other) == [], other


# ---------------------------------------------------------------- the setup's check

MATCHING = {
    "no slash, a file of the folder itself": ["*.md"],
    "one character": ["scenarios/case?.jsonl"],
    "a class": ["scenarios/[a-d]ases.jsonl"],
    "a class and a star": ["scenarios/[!x-z]*.jsonl"],
    "a folder": ["scenarios/"],
    "a folder further down": ["scenarios/late/"],
}
MATCHING_NOTHING = {
    "no slash never reaches a file further down": "cases.jsonl",
    "no slash, a star, nothing in the folder itself": "*.jsonl",
    "one character is not none": "scenarios/cases?.jsonl",
    "one character is not a slash": "scenarios?cases.jsonl",
    "a class that leaves the letter out": "scenarios/[x-z]ases.jsonl",
    "a folder that is not there": "evals/",
    "a file named as a folder": "scenarios/cases.jsonl/",
}


@pytest.mark.parametrize("patterns", list(MATCHING.values()), ids=list(MATCHING))
def test_a_pattern_of_the_rule_that_matches_a_file_of_the_folder_is_no_problem(served, tmp_path: Path, patterns: list[str]) -> None:
    lab = served()
    repo, name, clean = _base(lab, tmp_path)
    repo.write("scenarios/late/more.jsonl", repos.scenario_lines(("late-parcel",)))
    assert _checked(lab, name, with_files(clean, {"order-status": patterns})) == []


@pytest.mark.parametrize("pattern", list(MATCHING_NOTHING.values()), ids=list(MATCHING_NOTHING))
def test_a_pattern_of_the_rule_that_matches_no_file_is_the_one_problem(served, tmp_path: Path, pattern: str) -> None:
    lab = served()
    repo, name, clean = _base(lab, tmp_path)
    repo.write("scenarios/late/more.jsonl", repos.scenario_lines(("late-parcel",)))
    text = with_files(clean, {"order-status": [pattern]})
    assert _checked(lab, name, text) == [{"line": files_line(text, "order-status"), "key": KEY, "sentence": NO_MATCH}]


@pytest.mark.parametrize("pattern", ["!scenarios/cases.jsonl", "!scenarios/gone.jsonl", "!*.md", "!"])
def test_a_pattern_that_starts_with_an_exclamation_mark_is_one_problem_with_a_plain_sentence(served, tmp_path: Path, pattern: str) -> None:
    """There are no exclusions. A pattern that starts with `!` is one problem at the scenario's
    `files` line, under the key `scenarios.files`, with a sentence of its own that says so and
    does not repeat the pattern; it is not also matched, whether or not the rest of it names a
    file. A file holding one is not accepted, and nothing is written."""
    lab = served()
    repo, name, clean = _base(lab, tmp_path)
    text = with_files(clean, {"order-status": [CASES, pattern]})
    problems = _checked(lab, name, text)
    assert len(problems) == 1, problems
    (problem,) = problems
    assert problem["line"] == files_line(text, "order-status") and problem["key"] == KEY, problem
    sentence = problem["sentence"]
    assert sentence != NO_MATCH and "!" in sentence and len(sentence.split()) >= 6, sentence
    assert "\n" not in sentence and str(tmp_path) not in sentence
    if len(pattern) > 1:
        assert pattern not in json.dumps(problems, ensure_ascii=False) and pattern[1:] not in sentence
    reply = lab.accept(name, text)
    assert reply.status == 400, reply.text
    assert not (repo.folder / "poisson.toml").exists()


def test_an_exclusion_is_a_problem_of_the_text_itself_whatever_the_folder_holds(served, tmp_path: Path) -> None:
    """A text checked under a name that is no system yet has no folder to match in. An
    exclusion is still a problem: it is one of the text, not of what the folder holds."""
    lab = served()
    _, _, clean = _base(lab, tmp_path)
    fresh = clean.replace(f'"{repos.SYSTEM}"', '"not-a-system-yet"')
    assert fresh != clean
    problems = _checked(lab, "not-a-system-yet", with_files(fresh, {"order-status": ["!scenarios/cases.jsonl"]}))
    assert KEY in [p["key"] for p in problems], problems
    assert "!scenarios" not in json.dumps(problems)
