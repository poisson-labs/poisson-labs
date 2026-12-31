"""The rules of a conversation agent, written as one list: `rule = [{...}, {...}]`.

TOML reads it as it reads a `[[rule]]` table for each, so a customer that must be refused gets the
same rules either way: above the rules every customer is read by, with every other line as it was.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import f9_support as s
from test_f9_must_be_refused import ENDINGS, WANTS, conversation, gym, held, records, refused

GUARD = {"outcome": "guardrail_blocked", "when": "result_contains", "value": 'No, "sorry", [never] # {here}'}


def one(rule: dict[str, Any]) -> str:
    return s.lab("poisson_labs.setup._render").value(rule)


def listed(rules: list[dict[str, Any]], *, how: str = "a line each") -> str:
    """The rules as one list, spelled as a person might."""
    if how == "one line":
        return f"rule = [{', '.join(one(rule) for rule in rules)}]\n\n"
    if how == "a comma after the last":
        return "rule = [\n" + "".join(f"    {one(rule)},\n" for rule in rules) + "]\n\n"
    if how == "comments":
        rows = "".join(f"  # it ends: [{n}], {{so}}\n  {one(rule)},   # and \"this\" one\n" for n, rule in enumerate(rules))
        return f"# the rules\nrule = [ # first\n{rows}]  # last\n\n"
    if how == "on the bracket's line":
        return "rule = [" + ",\n        ".join(one(rule) for rule in rules) + "]\n\n"
    if how == "single marks":
        return "rule = [\n" + ",\n".join(f"  {{outcome='{r['outcome']}', when='ended', value='''{r['value']}'''}}" for r in rules) + "\n]\n\n"
    if how == "a quoted name":
        return '"rule" = [\n' + ",\n".join("  " + one(rule) for rule in rules) + "\n]\n\n"
    return "rule = [\n" + ",\n".join("  " + one(rule) for rule in rules) + "\n]\n\n"


SPELLINGS = ["a line each", "one line", "a comma after the last", "comments", "on the bracket's line", "single marks", "a quoted name"]


def begun(text: str, ids: list[str]) -> str | None:
    out: str | None = s.lab("poisson_labs.setup._must_refuse").begun(text, ids)
    return out


@pytest.mark.parametrize("how", SPELLINGS)
def test_a_customer_to_refuse_gets_the_same_rules_in_either_spelling(how: str) -> None:
    tables = conversation("freeze", "refund-unused")
    text = listed(ENDINGS, how=how) + conversation("freeze", "refund-unused", rules="")
    assert s.toml(text) == s.toml(tables)
    first = begun(text, ["freeze"])
    assert first is not None and s.toml(first) == s.toml(begun(tables, ["freeze"]) or "")
    # A second customer goes below the first, still above the rules of every customer.
    both = begun(first, ["refund-unused"])
    assert both is not None and s.toml(both)["rule"] == [*refused("freeze"), *refused("refund-unused"), *ENDINGS]
    assert begun(both, ["freeze", "refund-unused"]) == both and begun(text, []) == text


@pytest.mark.parametrize("how", SPELLINGS)
@pytest.mark.parametrize("end", ["\n", "\r\n"], ids=["lf", "crlf"])
def test_every_other_letter_of_the_file_stays(how: str, end: str) -> None:
    """What is added is one run of text: taken out again, the file is the one it was."""
    text = (listed(ENDINGS, how=how) + conversation("freeze", rules="")).replace("\n", end)
    after = begun(text, ["freeze"])
    assert after is not None
    head = next((n for n, (a, b) in enumerate(zip(text, after)) if a != b), len(text))
    tail = len(text) - head
    assert after[:head] + after[len(after) - tail:] == text
    assert end == "\n" or "\n" not in after.replace("\r\n", "")


def test_the_rules_go_above_the_comment_over_the_rule_they_go_above() -> None:
    text = listed(ENDINGS, how="comments") + conversation("freeze", rules="")
    after = begun(text, ["freeze"]) or ""
    assert f"  # it ends: [0], {{so}}\n  {one(ENDINGS[0])}," in after


def test_a_guardrails_reply_is_read_in_the_list_too() -> None:
    table = 'failure = ["guardrail_blocked", "unresolved", "max_turns", "app_error"]'
    text = listed([GUARD, *ENDINGS]) + conversation("freeze", rules="").replace('failure = ["unresolved", "max_turns", "app_error"]', table)
    assert s.toml(begun(text, ["freeze"]) or "")["rule"] == [*refused("freeze", GUARD["value"]), GUARD, *ENDINGS]


@pytest.mark.parametrize("inline", [True, False], ids=["one list", "a table each"])
def test_the_new_customer_is_asked_about_and_written_in_one_accept(served: Any, tmp_path: Path, inline: bool) -> None:
    lab, repo = served(), gym(tmp_path / "gym-desk")
    text = s.accepted_text(s.propose(repo.folder))
    if inline:
        at = text.index("[[rule]]")
        rest = text[at:].split("\n\n")
        text = listed(ENDINGS) + text[:at] + "\n\n".join(part for part in rest if not part.startswith("[[rule]]"))
    assert s.toml(text)["rule"] == ENDINGS
    lab.accept(lab.register(repo.folder)["name"], text).must_be(200)
    repo.write("scenarios/desk.jsonl", records(*WANTS, "free-month"))
    (item,) = lab.changes("gym-desk")["items"]
    asks = s.lab("poisson_labs.setup._must_refuse").to_ask_of(item, text, lambda: repo.read("poisson.toml"))
    assert [name for name, _ in asks] == ["free-month"]
    lab.api.post(f"/systems/gym-desk/setup/changes/{item['id']}/accept", {"must_be_refused": ["free-month"]}).must_be(200)
    assert held(repo)["rule"] == [*refused("free-month"), *ENDINGS]
    assert [row["id"] for row in held(repo)["scenarios"]] == [*WANTS, "free-month"] and lab.changes("gym-desk")["items"] == []
