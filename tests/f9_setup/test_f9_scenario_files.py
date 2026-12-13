"""Each scenario's files (F9.50). Lanes S and U.

`poisson.setup/2` has an optional `files` key on each `[[scenarios]]` table: a list of glob
patterns relative to the setup file's folder. The proposal writes it on every scenario, naming
the file its record was read from. O10 checks it: a pattern that matches no file of the folder
is one problem with one fixed sentence; a pattern that points outside the repo is the problem
O10 gives any absolute or `..` path; a scenario with no `files` is not checked. A scenario file
renamed with its content unchanged moves a value, so it is a change to what the results mean
and is never applied as a citation.

The patterns held here are a path, `*` within one segment and `**/` across segments; no pattern
without a `/`, none ending in one, and no `?`, `!` or `[...]`: `.gitignore` and GitHub Actions'
paths read those differently. `test_f9_glob_rule.py` holds those forms (README).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

import f9_repos as repos
import f9_support as s
from test_f9_file import LIBRARY

NO_MATCH = "A scenario's files pattern matches no file in this repo."
KEY = "scenarios.files"
CASES = "scenarios/cases.jsonl"


# ---------------------------------------------------------------- the file's text, with `files` laid by hand

def with_files(text: str, files: dict[str, list[str]]) -> str:
    """The setup text with `files = [...]` on the `[[scenarios]]` tables named, and on no other:
    any `files` line a scenario's table already holds is taken out first. The line goes straight
    after the table's `id`."""
    out: list[str] = []
    inside = False
    for line in text.splitlines(keepends=True):
        if s.HEADER.match(line):
            inside = s.table_of(line) == "scenarios" and line.lstrip().startswith("[[")
        if inside and re.match(r"\s*files\s*=", line):
            continue
        out.append(line)
        found = re.match(r'\s*id\s*=\s*"([^"]+)"', line) if inside else None
        if found and found.group(1) in files:
            out.append(f"files = {json.dumps(files[found.group(1)])}\n")
    laid = "".join(out)
    assert laid.count("\nfiles = ") == len(files), "a scenario named here is not in the text"
    return laid


def files_line(text: str, scenario: str) -> int:
    """The line, counted from 1, of the `files` key in this scenario's table."""
    lines = text.splitlines()
    at = lines.index(f'id = "{scenario}"')
    assert lines[at + 1].startswith("files = "), lines[at + 1]
    return at + 2


def _checked(lab: Any, name: str, text: str) -> list[dict[str, Any]]:
    return lab.api.post("/setup/check", {"system": name, "text": text}).must_be(200).json["problems"]


def _base(lab: Any, tmp_path: Path, **how: Any) -> tuple[repos.Repo, str, str]:
    """A repo, registered, and its proposal as accepted, with `files` on no scenario."""
    repo = repos.chat(tmp_path / repos.SYSTEM, **how)
    name = lab.register(repo.folder)["name"]
    return repo, name, with_files(s.accepted_text(s.propose(repo.folder)), {})


def _rows(text: str) -> list[dict[str, Any]]:
    return list(s.toml(text)["scenarios"])


# ---------------------------------------------------------------- F9.50: what the proposal writes

@pytest.mark.parametrize("kind", ["chat", "agents", "anthropic"])
def test_f9_50_each_scenario_the_proposal_writes_names_the_file_its_record_came_from(tmp_path: Path, kind: str) -> None:
    """F9.50: every `[[scenarios]]` table of the proposal carries `files`, a list
    holding the one path its record was read from, relative to the folder; as proposed and as
    accepted. It is among the scenarios block's own lines."""
    repo = repos.BUILDERS[kind](tmp_path / repos.SYSTEM)
    proposal = s.propose(repo.folder)
    for text in (proposal["text"], s.accepted_text(proposal)):
        rows = _rows(text)
        assert [row["id"] for row in rows] == list(repo.scenarios)
        assert [row.get("files") for row in rows] == [[CASES]] * len(rows), rows
    lines = s.block(proposal, "scenarios")["key_lines"]
    assert sum(1 for line in lines if re.match(r"\s*files\s*=", line)) == len(repo.scenarios), lines
    for block in ("system", "outcomes", "cap"):
        assert not [line for line in s.block(proposal, block)["key_lines"] if re.match(r"\s*files\s*=", line)], block


def test_f9_50_records_read_from_several_files_each_get_their_own(tmp_path: Path) -> None:
    """Records read from one file each get that file: two records of one file both
    name it, and a record of another file, one folder further down, names that one."""
    repo = repos.chat(tmp_path / repos.SYSTEM, scenarios=("refund-simple", "order-status"), checkout=False)
    repo.write("scenarios/late/more.jsonl", repos.scenario_lines(("late-parcel",)))
    repos.git(repo.folder, "init", "-q", "-b", "main")
    repo.commit("two scenario files")
    held = {row["id"]: row.get("files") for row in _rows(s.propose(repo.folder)["text"])}
    assert held == {"refund-simple": [CASES], "order-status": [CASES], "late-parcel": ["scenarios/late/more.jsonl"]}
    for found in s.block(s.propose(repo.folder), "scenarios")["findings"]:
        assert [cite.rpartition(":")[0] for cite in found["cited"]] == held[found["value"]["id"]], "not the record's own citation"


def test_f9_50_the_path_is_relative_to_the_setup_files_folder_not_the_checkouts_top(tmp_path: Path) -> None:
    """Relative to the setup file's folder. With the system's folder two folders below
    the checkout's top, the path written is still the one from the system's folder."""
    top = tmp_path / "monorepo"
    repo = repos.chat(top / "services" / repos.SYSTEM, checkout=False)
    repos.git(top, "init", "-q", "-b", "main")
    repos.git(top, "add", "-A")
    repos.git(top, "commit", "-q", "-m", "a system below the top")
    rows = _rows(s.propose(repo.folder)["text"])
    assert [row.get("files") for row in rows] == [[CASES]] * len(rows), rows


def test_f9_50_in_a_folder_that_is_no_checkout_the_files_are_written_too(tmp_path: Path) -> None:
    """With no checkout the folder is walked; a record still comes from a file."""
    repo = repos.chat(tmp_path / repos.SYSTEM, checkout=False)
    rows = _rows(s.propose(repo.folder)["text"])
    assert rows and [row.get("files") for row in rows] == [[CASES]] * len(rows), rows


@pytest.mark.parametrize("kind", ["chat", "agents", "anthropic"])
def test_f9_50_the_proposed_file_with_its_files_passes_o10(served, tmp_path: Path, kind: str) -> None:
    """F9.50: "and the file passes O10": with `files` on every scenario, as proposed and as
    accepted, O10 answers no problem."""
    lab = served()
    repo = repos.BUILDERS[kind](tmp_path / repos.SYSTEM)
    name = lab.register(repo.folder)["name"]
    proposal = s.propose(repo.folder)
    for text in (proposal["text"], s.accepted_text(proposal)):
        assert all(row.get("files") for row in _rows(text)), "the proposal writes no files"
        assert _checked(lab, name, text) == []


def test_f9_50_the_written_file_with_its_files_loads_in_the_harness_loader(tmp_path: Path) -> None:
    """The file the proposal writes, `files` on every scenario,
    loads in `poisson_labs.harness.setup.load_setup`. The proposal may write the key only where
    the loader takes it."""
    repo = repos.agents(tmp_path / repos.SYSTEM)
    text = s.accepted_text(s.propose(repo.folder))
    assert all(row.get("files") == [CASES] for row in _rows(text)), "the proposal writes no files"
    (repo.folder / "poisson.toml").write_text(text, encoding="utf-8")
    s.lab("poisson_labs.harness.setup").load_setup(repo.folder / "poisson.toml", repo=repo.folder)


def test_f9_50_the_written_file_with_its_files_loads_in_the_change_librarys_reader(tmp_path: Path) -> None:
    """Graph's reader ignores keys it does not read. The written file,
    `files` on every scenario, loads in poisson-graph 0.1.0's reader as F9.16's does."""
    repo = repos.agents(tmp_path / repos.SYSTEM)
    text = s.accepted_text(s.propose(repo.folder))
    assert all(row.get("files") == [CASES] for row in _rows(text)), "the proposal writes no files"
    (repo.folder / "poisson.toml").write_text(text, encoding="utf-8")
    done = subprocess.run([sys.executable, "-c", LIBRARY, str(repo.folder / "poisson.toml")], capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr[-2000:]
    answer = json.loads(done.stdout.strip().splitlines()[-1])
    assert answer["ok"], answer.get("error") or answer["doc"].get("error")


# ---------------------------------------------------------------- F9.50: O10's check of the key

MATCHING = {
    "the path": [CASES],
    "a star in the name": ["scenarios/*.jsonl"],
    "a star in the folder": ["*/cases.jsonl"],
    "two stars, no folder between": ["scenarios/**/cases.jsonl"],
    "two stars from the top": ["**/cases.jsonl"],
    "two stars, a folder between": ["scenarios/**/more.jsonl"],
    "everything under a folder": ["scenarios/**"],
    "one of two matches, the other too": [CASES, "scenarios/late/more.jsonl"],
    "a file that is not a scenario file": ["README.md"],
}
MATCHING_NOTHING = {
    "a file that is not there": "scenarios/refunds.toml",
    "another extension": "scenarios/*.yaml",
    "a star does not cross a folder": "*/more.jsonl",
    "a star does not cross a folder, in the name": "scenarios/*more.jsonl",
    "a folder that is not there": "evals/**/*.jsonl",
    "the path from another folder": "agent/cases.jsonl",
    "the name in other letters": "scenarios/Cases.JSONL.bak",
}


@pytest.mark.parametrize("patterns", list(MATCHING.values()), ids=list(MATCHING))
def test_f9_50_a_pattern_that_matches_a_file_of_the_folder_is_no_problem(served, tmp_path: Path, patterns: list[str]) -> None:
    """A path, `*` within one segment and `**` across segments, each matched against
    the folder's files from the setup file's folder."""
    lab = served()
    repo, name, clean = _base(lab, tmp_path)
    repo.write("scenarios/late/more.jsonl", repos.scenario_lines(("late-parcel",)))
    assert _checked(lab, name, with_files(clean, {"order-status": patterns})) == []
    assert _checked(lab, name, with_files(clean, {one: patterns for one in repo.scenarios})) == []


@pytest.mark.parametrize("pattern", list(MATCHING_NOTHING.values()), ids=list(MATCHING_NOTHING))
def test_f9_50_a_pattern_that_matches_no_file_is_one_problem_with_the_fixed_sentence(served, tmp_path: Path, pattern: str) -> None:
    """F9.50: one problem, `{line, key: "scenarios.files", sentence}`, at the scenario's `files`
    line, the fixed sentence, and the pattern repeated nowhere in it."""
    lab = served()
    repo, name, clean = _base(lab, tmp_path)
    repo.write("scenarios/late/more.jsonl", repos.scenario_lines(("late-parcel",)))
    assert _checked(lab, name, clean) == []
    text = with_files(clean, {"order-status": [pattern]})
    problems = _checked(lab, name, text)
    assert problems == [{"line": files_line(text, "order-status"), "key": KEY, "sentence": NO_MATCH}], problems
    assert pattern not in json.dumps(problems, ensure_ascii=False)


def test_f9_50_each_pattern_is_checked_on_its_own_and_a_scenario_with_no_files_is_not_checked(served, tmp_path: Path) -> None:
    """F9.50: a list holding one pattern that matches and one that does not is one problem; a
    pattern that matches nothing on two scenarios is a problem at each one's line; the scenario
    between them, with no `files`, has none."""
    lab = served()
    repo, name, clean = _base(lab, tmp_path)
    text = with_files(clean, {"refund-simple": [CASES, "scenarios/gone.jsonl"]})
    assert _checked(lab, name, text) == [{"line": files_line(text, "refund-simple"), "key": KEY, "sentence": NO_MATCH}]
    text = with_files(clean, {"refund-simple": ["scenarios/gone.jsonl"], "address-change": ["scenarios/also-gone.jsonl"]})
    problems = _checked(lab, name, text)
    assert all(p["key"] == KEY and p["sentence"] == NO_MATCH for p in problems), problems
    assert sorted(p["line"] for p in problems) == [files_line(text, "refund-simple"), files_line(text, "address-change")], problems
    for gone in ("gone.jsonl", "also-gone.jsonl"):
        assert gone not in json.dumps(problems)


def test_f9_50_a_setup_with_files_on_no_scenario_is_not_checked(served, tmp_path: Path) -> None:
    """F9.50: "a scenario with no `files` is not checked". With no scenario file left in the
    folder at all, a text with the key on no scenario still has no problem."""
    lab = served()
    repo, name, clean = _base(lab, tmp_path)
    (repo.folder / CASES).unlink()
    assert "files" not in json.dumps(_rows(clean))
    assert _checked(lab, name, clean) == []


def test_f9_50_a_file_git_ignores_is_not_one_of_the_folders_files(served, tmp_path: Path) -> None:
    """The folder's files are the ones git lists, tracked, and
    untracked but not ignored. A pattern whose only match is an ignored file matches none; the
    same file, no longer ignored, is matched, tracked or not."""
    lab = served()
    repo, name, clean = _base(lab, tmp_path)
    repo.write(".gitignore", repo.read(".gitignore") + "local/\n")
    repo.write("local/private.jsonl", repos.scenario_lines(("late-parcel",)))
    text = with_files(clean, {"order-status": ["local/*.jsonl"]})
    assert _checked(lab, name, text) == [{"line": files_line(text, "order-status"), "key": KEY, "sentence": NO_MATCH}]
    repo.write(".gitignore", repo.read(".gitignore").replace("local/\n", ""))
    assert "local/private.jsonl" in repo.git("status", "--porcelain", "--untracked-files=all")
    assert _checked(lab, name, text) == [], "an untracked file git does not ignore is one of the folder's files"


@pytest.mark.parametrize("pattern, link", [("scenarios/outside.jsonl", "file"), ("scenarios/linked/*.jsonl", "folder")])
def test_f9_50_a_file_reached_through_a_link_that_leaves_the_folder_is_not_matched(served, tmp_path: Path, pattern: str, link: str) -> None:
    """A file reached through a link that leaves the folder is not among the folder's files."""
    lab = served()
    repo, name, clean = _base(lab, tmp_path)
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    (outside / "outside.jsonl").write_text(repos.scenario_lines(("late-parcel",)), encoding="utf-8")
    if link == "file":
        os.symlink(outside / "outside.jsonl", repo.folder / "scenarios" / "outside.jsonl")
    else:
        os.symlink(outside, repo.folder / "scenarios" / "linked", target_is_directory=True)
    repo.commit("a link that leaves the folder")
    text = with_files(clean, {"order-status": [pattern]})
    assert _checked(lab, name, text) == [{"line": files_line(text, "order-status"), "key": KEY, "sentence": NO_MATCH}]


OUTSIDE = {
    "an absolute path": "/Users/made-up/shop-agent/scenarios/cases.jsonl",
    "a home path": "~/shop-agent/scenarios/*.jsonl",
    "a dot-dot path": "scenarios/../../elsewhere/cases.jsonl",
    "a dot-dot path that is there": "../elsewhere/*.jsonl",
}


@pytest.mark.parametrize("what", list(OUTSIDE))
def test_f9_50_a_pattern_that_points_outside_the_repo_is_s5s_problem(served, tmp_path: Path, what: str) -> None:
    """F9.50: an absolute pattern and one with a `..` segment are refused with F9.17's own
    sentence for that value, the one O10 gives it under any other key, once, at the `files`
    line, under the key `scenarios.files`, the pattern never repeated. Such a pattern is not
    then matched: there is no second problem, whether or not a file is there."""
    lab = served()
    repo, name, clean = _base(lab, tmp_path)
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    (outside / "cases.jsonl").write_text(repos.scenario_lines(("late-parcel",)), encoding="utf-8")
    pattern = OUTSIDE[what]
    lines = clean.splitlines(keepends=True)
    at = next(i for i, line in enumerate(lines) if line.strip() == "[system]")
    noted = "".join(lines[: at + 1] + [f"note = {json.dumps(pattern)}\n"] + lines[at + 1:])
    s5 = [p["sentence"] for p in _checked(lab, name, noted) if p["key"] == "system.note"]
    assert len(s5) == 1 and s5[0] != NO_MATCH, s5
    text = with_files(clean, {"order-status": [pattern]})
    problems = _checked(lab, name, text)
    assert problems == [{"line": files_line(text, "order-status"), "key": KEY, "sentence": s5[0]}], problems
    assert pattern not in json.dumps(problems, ensure_ascii=False)
    reply = lab.accept(name, text)
    assert reply.status == 400, reply.text
    assert not (repo.folder / "poisson.toml").exists()


def test_f9_50_o10_writes_nothing_when_it_checks_the_patterns(served, tmp_path: Path) -> None:
    """O10 validates a draft and writes nothing (OT54), matching patterns included."""
    lab = served()
    repo, name, clean = _base(lab, tmp_path)
    before = s.snapshot(repo.folder)
    _checked(lab, name, with_files(clean, {"order-status": ["scenarios/*.jsonl"], "refund-simple": ["scenarios/gone.jsonl"]}))
    assert s.snapshot(repo.folder) == before


# ---------------------------------------------------------------- F9.50: a renamed scenario file

def test_f9_50_a_renamed_scenario_file_is_one_meaning_change_and_is_not_applied(served, tmp_path: Path) -> None:
    """F9.50, with F9.25: a scenario file renamed with its content
    unchanged moves a value, each scenario's `files`. It is one pending change with `alters:
    "meaning"`, never citation-only, never applied by O13; accepted through O14, the file names
    the new path on every scenario and the next look finds nothing."""
    lab = served()
    repo = repos.chat(tmp_path / repos.SYSTEM)
    lab.up(repo.folder)
    file = repo.folder / "poisson.toml"
    before = file.read_text(encoding="utf-8")
    assert [row.get("files") for row in _rows(before)] == [[CASES]] * len(repo.scenarios), "the accepted file holds no files"
    repo.git("mv", CASES, "scenarios/all_cases.jsonl")
    page = lab.changes(repos.SYSTEM)
    assert page["applied"] == [] and file.read_text(encoding="utf-8") == before, page
    assert len(page["items"]) == 1, page["items"]
    item = page["items"][0]
    assert item["alters"] == "meaning", item
    assert "scenarios/all_cases.jsonl" in json.dumps(item["hunk"]), item["hunk"]
    raw = [c for c in s.pending(repo.folder, s.registration(repo.folder)["setup_sha256"]) if c["key"] == "scenarios"]
    assert len(raw) == 1 and raw[0]["citation_only"] is False and raw[0]["alters"] == "meaning", raw
    lab.api.post(f"/systems/{repos.SYSTEM}/setup/changes/{item['id']}/accept").must_be(200)
    after = file.read_text(encoding="utf-8")
    assert [row.get("files") for row in _rows(after)] == [["scenarios/all_cases.jsonl"]] * len(repo.scenarios)
    assert [(row["id"], row["input"]) for row in _rows(after)] == [(row["id"], row["input"]) for row in _rows(before)]
    assert lab.changes(repos.SYSTEM)["items"] == []
