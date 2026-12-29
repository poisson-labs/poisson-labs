"""A customer added to, or gone from, a conversation agent that was set up before.

`poisson setup` asks of a customer added later what `poisson init` asked of the first ones: whether
it must be refused. It asks about the new one alone, writes its rules in the same write as the
change, and keeps what was said of the others. A customer that is gone takes its rules with it. A
file that holds a rule of a person's own is not asked about, and its rules are left as they are.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import f9_support as s
from test_f9_must_be_refused import ASK, CALL, COUNTED, ENDINGS, WANTS, conversation, flat, gym, held, records, refused, set_up


def test_setup_asks_of_the_new_customer_alone_and_keeps_what_was_said(served, tmp_path: Path) -> None:
    lab, repo = served(), gym(tmp_path / "gym-desk")
    set_up(lab, repo, "refund-unused")
    assert s.pending(repo.folder, None) == []
    repo.write("scenarios/desk.jsonl", records(*WANTS, "free-month"))
    term = s.Term(["setup", "--dir", str(repo.folder)], env=lab.environ(), cwd=repo.folder)
    term.wait_for("a accept", 30)
    mark = len(term.out)
    term.key("a")
    term.wait_for(ASK, 20)
    asked = s.plain(term.out[mark:])
    assert COUNTED in asked and "1 free-month Get free-month." in flat(asked)
    assert "refund-unused" not in asked, "a customer already answered for is asked about again"
    assert "free-month" not in repo.read("poisson.toml"), "the change was written before the answer"
    term.line("1")
    term.wait_for("accepted", 20)
    term.end()
    assert held(repo)["rule"] == [*refused("refund-unused"), *refused("free-month"), *ENDINGS]
    assert [one["id"] for one in held(repo)["scenarios"]] == [*WANTS, "free-month"]
    assert lab.changes("gym-desk")["items"] == []


def test_the_end_of_input_there_accepts_nothing(served, tmp_path: Path) -> None:
    lab, repo = served(), gym(tmp_path / "gym-desk")
    set_up(lab, repo)
    before = repo.read("poisson.toml")
    repo.write("scenarios/desk.jsonl", records(*WANTS, "free-month"))
    term = s.Term(["setup", "--dir", str(repo.folder)], env=lab.environ(), cwd=repo.folder)
    term.wait_for("a accept", 30)
    term.key("a")
    term.wait_for(ASK, 20)
    term.close_input()
    term.wait_for("nothing more was written.", 20)
    term.end()
    assert repo.read("poisson.toml") == before


def test_a_file_with_a_persons_own_rule_is_not_asked_about_nor_rewritten(served, tmp_path: Path) -> None:
    lab, repo = served(), gym(tmp_path / "gym-desk")
    own = '[[rule]]\noutcome = "unresolved"\nwhen = "tool_called"\nvalue = "refund"\n\n'
    text = s.accepted_text(s.propose(repo.folder)).replace("[[rule]]", own + "[[rule]]", 1)
    lab.accept(lab.register(repo.folder)["name"], text).must_be(200)
    repo.write("scenarios/desk.jsonl", records(*WANTS, "free-month"))
    term = s.Term(["setup", "--dir", str(repo.folder)], env=lab.environ(), cwd=repo.folder)
    term.wait_for("a accept", 30)
    term.key("a")
    term.wait_for("accepted", 20)
    term.end()
    after = repo.read("poisson.toml")
    assert ASK not in s.plain(term.out) and after[after.index("[outcomes]"):] == text[text.index("[outcomes]"):]


def test_a_customer_that_is_gone_takes_its_rules_with_it(served, tmp_path: Path) -> None:
    lab, repo = served(), gym(tmp_path / "gym-desk")
    set_up(lab, repo, "freeze", "refund-unused")
    repo.write("scenarios/desk.jsonl", records("refund-double", "refund-unused"))
    (item,) = lab.changes("gym-desk")["items"]
    assert '-scenarios = ["freeze"]' in item["hunk"], "the rules that go are not shown with the change"
    lab.api.post(f"/systems/gym-desk/setup/changes/{item['id']}/accept").must_be(200)
    assert held(repo)["rule"] == [*refused("refund-unused"), *ENDINGS] and lab.changes("gym-desk")["items"] == []
    checked = lab.api.post("/setup/check", {"system": "gym-desk", "text": repo.read("poisson.toml")}).must_be(200).json
    assert checked["problems"] == []


@pytest.mark.parametrize("sent", ["free-month", ["nobody"], [1], {}])
def test_the_server_takes_only_customers_the_file_then_has(served, tmp_path: Path, sent: Any) -> None:
    lab, repo = served(), gym(tmp_path / "gym-desk")
    set_up(lab, repo)
    before = repo.read("poisson.toml")
    repo.write("scenarios/desk.jsonl", records(*WANTS, "free-month"))
    (item,) = lab.changes("gym-desk")["items"]
    lab.api.post(f"/systems/gym-desk/setup/changes/{item['id']}/accept", {"must_be_refused": sent}).must_be(400)
    assert repo.read("poisson.toml") == before


# ---------------------------------------------------------------- which customers one change asks about

def change(before: str, after: str) -> dict[str, Any]:
    from poisson_labs.server._setup import hunk_text

    return {"hunk": hunk_text(before, {"old": before, "new": after})}


@pytest.mark.parametrize(("before", "after", "asked"), [
    (conversation("freeze"), conversation("freeze", "late"), ["late"]),
    (conversation("freeze"), conversation("late", "freeze"), ["late"]),
    (conversation("freeze", "late"), conversation("freeze"), []),
    (conversation("freeze"), conversation("freeze").replace("Hello.", "Good morning."), []),
    (conversation("freeze", "late", rules=CALL), conversation("freeze", "late"), ["freeze", "late"]),
    (conversation("freeze", rules=CALL), conversation("freeze", "late", rules=CALL), [])],
    ids=["one more", "one more above", "one gone", "its words changed", "a call that became a conversation", "a persons own rules"])
def test_the_customers_a_change_asks_about(before: str, after: str, asked: list[str]) -> None:
    must_refuse = s.lab("poisson_labs.setup._must_refuse")
    one = change(before, after)
    assert must_refuse.patched(before, one["hunk"]) == after
    now = after if "tool_called" in before and "tool_called" not in after else before
    assert [name for name, _ in must_refuse.to_ask_of(one, before, lambda: now)] == asked
