"""The rules of a conversation agent, written as one list: `rule = [{...}, {...}]`.

TOML reads it as it reads a `[[rule]]` table for each, so a customer that must be refused gets the
same rules either way: above the rules every customer is read by, with every other line as it was.
A customer that is gone is taken out of them either way too.
"""

from __future__ import annotations

import re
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


# ---------------------------------------------------------------- a customer that is gone

GONE, STAY, OTHER = "freeze", "refund-unused", "refund-double"


def ours(value: str, *ids: str) -> dict[str, Any]:
    return {"outcome": "unresolved", "when": "tool_called", "value": value, "scenarios": list(ids)}


#: A rule for the customer that goes at each end and in the middle, one for it and another, one for
#: every customer, and a value that reads like the key a name is taken out of.
RULES = [ours("one", GONE), ours('scenarios = ["freeze"], }', STAY), ours("two", GONE, STAY), *ENDINGS, ours("three", STAY, GONE, OTHER), ours("four", GONE)]
LEFT = [ours('scenarios = ["freeze"], }', STAY), ours("two", STAY), *ENDINGS, ours("three", STAY, OTHER)]


def spelled(rules: list[dict[str, Any]], how: str) -> str:
    if how != "single marks":
        return listed(rules, how=how)
    rows = ["  {" + ", ".join([f"outcome='{r['outcome']}'", f"when='{r['when']}'", f"value='''{r['value']}'''",
                               *([f"'scenarios'=[{','.join(repr(name) for name in r['scenarios'])}]"] if "scenarios" in r else [])]) + "}" for r in rules]
    return "rule = [\n" + ",\n".join(rows) + "\n]\n\n"


def desk_with(folder: Path, rules: str) -> tuple[Any, str]:
    """The desk's repo and its accepted file, with these rules on top in place of its own."""
    repo = gym(folder)
    text = s.accepted_text(s.propose(repo.folder))
    at = text.index("[[rule]]")
    rest = [part for part in text[at:].split("\n\n") if not part.startswith("[[rule]]")]
    return repo, rules + text[:at] + "\n\n".join(rest)


def without_the_customer(repo: Any, text: str) -> str:
    """The file with the one change taken that says the customer is gone."""
    repo.folder.joinpath("poisson.toml").write_bytes(text.encode("utf-8"))
    repo.write("scenarios/desk.jsonl", records(OTHER, STAY))
    (change,) = [one for one in s.pending(repo.folder, None) if one["key"] == "scenarios"]
    assert change["hunk"] is not None and text.count(change["hunk"]["old"]) == 1, change["evidence"]
    return text.replace(change["hunk"]["old"], change["hunk"]["new"])


def letters(text: str) -> str:
    """The rules' text with what a rule or a name taken out of a list takes with it left out of account:
    the blanks, and the comma after the last of a list."""
    return re.sub(r",(?=[\]}])", "", "".join(text.split()))


@pytest.mark.parametrize("how", SPELLINGS)
@pytest.mark.parametrize("end", ["\n", "\r\n"], ids=["lf", "crlf"])
def test_a_customer_that_is_gone_is_taken_out_of_either_spelling(tmp_path: Path, how: str, end: str) -> None:
    repo, text = desk_with(tmp_path / "gym-desk", spelled(RULES, how))
    text = text.replace("\n", end)
    assert s.toml(text)["rule"] == RULES
    after = without_the_customer(repo, text)
    assert s.toml(after)["rule"] == LEFT
    assert [row["id"] for row in s.toml(after)["scenarios"]] == [OTHER, STAY]
    assert end == "\n" or "\n" not in after.replace("\r\n", "")
    # Every other letter of the list stays, the comments of a rule that goes among them.
    was, now = (one[:one.index("schema = ")] for one in (text, after))
    want = was
    for n, rule in enumerate(RULES):
        if rule not in LEFT:
            new = [one for one in LEFT if one["value"] == rule["value"]]
            old_row, new_row = spelled([rule], how), spelled(new, how) if new else ""
            if how == "comments":
                old_row, new_row = one(rule), one(new[0]) if new else ""
            else:
                old_row, new_row = (x[x.index("{"):x.rindex("}") + 1] if x else "" for x in (old_row, new_row))
            assert want.count(old_row) == 1
            want = want.replace(old_row + ("," if not new and old_row + "," in want else ""), new_row)
    assert letters(now) == letters(want)


def test_the_same_change_leaves_the_same_rules_as_a_table_each(tmp_path: Path) -> None:
    render = s.lab("poisson_labs.setup._render")
    tables = "\n".join(render.Section("rule", "outcomes", array=True, lines=[(k, v, None) for k, v in rule.items()]).text() for rule in RULES)
    repo, text = desk_with(tmp_path / "gym-desk", "")
    assert s.toml(without_the_customer(repo, text + "\n" + tables))["rule"] == LEFT


def test_the_lines_of_a_list_stand_as_they_were_but_for_the_rules_that_go(tmp_path: Path) -> None:
    first, last = ours("one", GONE), ours("two", GONE, STAY)
    rows = f"rule = [  # ours\n  # never\n  {one(first)},  # the freeze\n\n  {one(last)},\n" + "".join(f"  {one(r)},\n" for r in ENDINGS) + "]  # all\n\n"
    repo, text = desk_with(tmp_path / "gym-desk", rows)
    after = without_the_customer(repo, text)
    want = rows.replace(f"  {one(first)},  # the freeze\n", "  # the freeze\n").replace(one(last), one(ours("two", STAY)))
    assert after.startswith(want)


def test_a_list_whose_every_rule_goes_is_an_empty_one(tmp_path: Path) -> None:
    repo, text = desk_with(tmp_path / "gym-desk", listed([ours("one", GONE)], how="one line"))
    after = without_the_customer(repo, text)
    assert s.toml(after)["rule"] == [] and after.startswith("rule = []\n")


@pytest.mark.parametrize("inline", [True, False], ids=["one list", "a table each"])
def test_the_customer_that_is_gone_is_taken_out_in_one_accept(served: Any, tmp_path: Path, inline: bool) -> None:
    lab, repo = served(), gym(tmp_path / "gym-desk")
    text = s.lab("poisson_labs.setup._must_refuse").begun(s.accepted_text(s.propose(repo.folder)), [GONE, STAY])
    if inline:
        rules, at = s.toml(text)["rule"], text.index("[[rule]]")
        text = listed(rules) + text[:at] + "\n\n".join(part for part in text[at:].split("\n\n") if not part.startswith("[[rule]]"))
    lab.accept(lab.register(repo.folder)["name"], text).must_be(200)
    repo.write("scenarios/desk.jsonl", records(OTHER, STAY))
    (item,) = lab.changes("gym-desk")["items"]
    lab.api.post(f"/systems/gym-desk/setup/changes/{item['id']}/accept").must_be(200)
    assert held(repo)["rule"] == [*refused(STAY), *ENDINGS] and GONE not in repo.read("poisson.toml")
    assert lab.changes("gym-desk")["items"] == []
