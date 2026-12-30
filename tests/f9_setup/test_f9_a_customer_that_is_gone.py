"""A customer that is gone leaves no rule behind that names it.

A rule of the setup file may be for some scenarios alone (`scenarios = [...]`), and a file that
holds a rule naming a scenario it does not have loads for no run. So the change that takes a
customer out takes its name out of every rule, wherever the rule stands in the file and whoever
wrote it: a rule for that customer alone goes with it, and a rule for several loses the name. Both
are lines of the change a person is shown before they accept it, and every other line is as it was.

An accepted change that would leave a file that does not load is refused, and nothing is written.
"""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

import pytest

import f9_repos as repos
import f9_support as s
from test_f9_must_be_refused import WANTS, gym, records

GONE, STAY, OTHER = "freeze", "refund-unused", "refund-double"
FAILS = '[[rule]]   # a rule of ours\noutcome = "unresolved"\nwhen = "tool_called"\nvalue = "{}"\nscenarios = {}\n\n'


def rule(value: str, *ids: str) -> dict[str, Any]:
    return {"outcome": "unresolved", "when": "tool_called", "value": value, **({"scenarios": list(ids)} if ids else {})}


def laid(repo: repos.Repo, where: str, *rules: str) -> str:
    """The proposed file, accepted, with these rules put above the scenarios, between them and
    `[axes.scenario]`, first of the outcomes' rules, or at the end of the file."""
    text = s.accepted_text(s.propose(repo.folder))
    own = "".join(rules)
    if where == "at the end":
        return text.rstrip("\n") + "\n\n" + own.rstrip("\n") + "\n"
    at = {"above the scenarios": "[[scenarios]]", "above the axis": "[axes.scenario]", "among the rules": "[[rule]]"}[where]
    assert at in text
    return text.replace(at, own + at, 1)


def leave(lab: Any, repo: repos.Repo, text: str, *left: str) -> dict[str, Any]:
    """The file accepted, then the repo without the other customers: the one change that says so."""
    lab.accept(lab.register(repo.folder)["name"], text).must_be(200)
    repo.write("scenarios/desk.jsonl", records(*left))
    (item,) = lab.changes("gym-desk")["items"]
    return item


def accept(lab: Any, item: dict[str, Any]) -> Any:
    return lab.api.post(f"/systems/gym-desk/setup/changes/{item['id']}/accept")


def outside(text: str) -> str:
    """The file with its scenarios, its axis and this file's own rules left out."""
    skip, out = False, []
    for line in text.splitlines():
        if line.startswith("["):
            skip = line.startswith(("[[scenarios]]", "[axes.scenario]", "[[rule]]   # a rule of ours"))
        if not skip and line.strip():
            out.append(line)
    return "\n".join(out)


@pytest.mark.parametrize("where", ["above the scenarios", "above the axis", "among the rules", "at the end"])
def test_a_persons_rule_for_that_customer_goes_and_one_for_several_loses_its_name(served, tmp_path: Path, where: str) -> None:
    lab, repo = served(), gym(tmp_path / "gym-desk")
    text = laid(repo, where, FAILS.format("one", f'["{GONE}"]'), FAILS.format("two", f'["{GONE}", "{STAY}"]  # both'), FAILS.format("three", f'["{STAY}"]'))
    item = leave(lab, repo, text, OTHER, STAY)
    shown = item["hunk"].splitlines()
    assert f'-scenarios = ["{GONE}"]' in shown and '-value = "one"' in shown
    assert f'-scenarios = ["{GONE}", "{STAY}"]  # both' in shown and f'+scenarios = ["{STAY}"]  # both' in shown
    assert not any(line[:1] in "+-" and '"three"' in line for line in shown)
    accept(lab, item).must_be(200)
    after = repo.read("poisson.toml")
    held = tomllib.loads(after)
    assert [one for one in held["rule"] if one["when"] == "tool_called"] == [rule("two", STAY), rule("three", STAY)]
    assert outside(after) == outside(text) and GONE not in after
    assert lab.api.post("/setup/check", {"system": "gym-desk", "text": after}).must_be(200).json["problems"] == []


@pytest.mark.parametrize(("names", "left"), [
    (f'[\n  "{STAY}",   # the late one\n  "{GONE}",\n  # and nobody else\n]', f'[\n  "{STAY}",   # the late one\n  # and nobody else\n]'),
    (f'[\n  "{GONE}",   # asked twice\n  "{STAY}"\n]', f'[\n  # asked twice\n  "{STAY}"\n]'),
    (f"['{STAY}', '{GONE}']", f"['{STAY}']"),
    (f'["{STAY}","{GONE}","{OTHER}"]', f'["{STAY}","{OTHER}"]'),
    (f'["{STAY}", "{GONE}" ,]', f'["{STAY}", ]')],
    ids=["over several lines", "first of several lines", "the last, in single marks", "with no spaces", "with a comma after it"])
def test_the_rest_of_a_rules_names_stand_as_they_were_written(tmp_path: Path, names: str, left: str) -> None:
    repo = gym(tmp_path / "gym-desk")
    text = laid(repo, "at the end", FAILS.format("two", names))
    repo.write("poisson.toml", text)
    repo.write("scenarios/desk.jsonl", records(OTHER, STAY))
    (change,) = [one for one in s.pending(repo.folder, None) if one["key"] == "scenarios"]
    after = text.replace(change["hunk"]["old"], change["hunk"]["new"])
    assert after.endswith(FAILS.format("two", left).rstrip("\n") + "\n"), after[-300:]


def test_a_rule_for_two_customers_that_are_both_gone_goes(tmp_path: Path) -> None:
    repo = gym(tmp_path / "gym-desk")
    text = laid(repo, "at the end", "# what we never do\n", FAILS.format("two", f'["{GONE}", "{STAY}"]'))
    repo.write("poisson.toml", text)
    repo.write("scenarios/desk.jsonl", records(OTHER))
    (change,) = [one for one in s.pending(repo.folder, None) if one["key"] == "scenarios"]
    after = text.replace(change["hunk"]["old"], change["hunk"]["new"])
    assert "rule of ours" not in after and "# what we never do" in after, "a person's comment above a rule that goes is theirs"


def test_a_change_that_would_leave_a_file_that_does_not_load_is_refused(served, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The change is made to leave a rule that names the customer: the refusal is the setup
    check's own, and the file, its acceptance and the change are as they were."""
    drift = s.lab("poisson_labs.setup._drift")
    lab, repo = served(), gym(tmp_path / "gym-desk")
    item = leave(lab, repo, laid(repo, "at the end", FAILS.format("one", f'["{STAY}"]')), OTHER, STAY)
    whole = drift.pending

    def leaves_it(folder: Any, accepted: Any) -> list[dict[str, Any]]:
        changes = whole(folder, accepted)
        for one in changes:
            one["hunk"]["new"] = one["hunk"]["new"].replace(f'id = "{STAY}"', 'id = "another"')
        return changes

    before, was = repo.read("poisson.toml"), lab.setup_of("gym-desk")
    monkeypatch.setattr(drift, "pending", leaves_it)
    monkeypatch.setattr(s.lab(), "pending", leaves_it)
    (item,) = lab.changes("gym-desk")["items"]
    reply = accept(lab, item)
    reply.must_be_error(400, "bad_request", "invalid_setup")
    assert "[rule] scenarios" in reply.json["sentence"], reply.json
    assert repo.read("poisson.toml") == before
    now = lab.setup_of("gym-desk")
    assert (now["accepted_sha256"], now["accepted_at"]) == (was["accepted_sha256"], was["accepted_at"])
    assert [one["id"] for one in lab.changes("gym-desk")["items"]] == [item["id"]]


def test_the_ids_these_tests_use_are_the_desks() -> None:
    assert {GONE, STAY, OTHER} == set(WANTS)
