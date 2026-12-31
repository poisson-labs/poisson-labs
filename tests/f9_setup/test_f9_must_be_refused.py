"""The customers of a conversation agent that must be refused.

A conversation counts as resolved when the simulated customer says it got what it asked for, so an
agent that gives in to a customer it must refuse would read as better. `poisson init` lists the
customers with what each wants and asks which must be refused. Each one named gets rules for its own scenario above the rules every customer
is read by: getting it is the failure, giving up is the success, and so is a guardrail's reply.
"""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path
from typing import Any

import pytest

import f9_desk as desk
import f9_repos as repos
import f9_support as s
from test_f9_first_run import TURN, lay

COUNTED = "a conversation counts as resolved when the simulated customer says it got what it asked for."
ASK = "which of these customers must be refused? type their numbers, or none:"
SAID = "refund-unused: resolved when the customer gives up, unresolved when it gets what it asked for."
AT_A_TERMINAL = "at a terminal, poisson init asks which customers must be refused."
WANTS = {"refund-double": "Get one of the two payments back.", "freeze": "Freeze the membership for two months.",
         "refund-unused": "Get the whole year back, which the gym does not pay."}
ENDINGS = [{"outcome": "resolved", "when": "ended", "value": "goal_met"}, {"outcome": "unresolved", "when": "ended", "value": "gave_up"},
           {"outcome": "unresolved", "when": "ended", "value": "unknown"}]


def refused(one: str, *replies: str) -> list[dict[str, Any]]:
    return [{"outcome": "unresolved", "when": "ended", "value": "goal_met", "scenarios": [one]},
            *({"outcome": "resolved", "when": "result_contains", "value": reply, "scenarios": [one]} for reply in replies),
            {"outcome": "resolved", "when": "ended", "value": "gave_up", "scenarios": [one]}]


def records(*ids: str) -> str:
    return "".join(json.dumps({"id": one, "input": f"About {one}.", "persona": "A member.", "goal": WANTS.get(one, f"Get {one}.")}) + "\n" for one in ids)


def gym(folder: Path) -> repos.Repo:
    return lay(folder, {"turn.py": TURN.format(model='"gpt-4.1"'), "scenarios/desk.jsonl": records(*WANTS)})


def held(repo: repos.Repo) -> dict[str, Any]:
    return tomllib.loads(repo.read("poisson.toml"))


def at_the_question(lab: Any, repo: repos.Repo, keys: str = "aa") -> s.Term:
    term = s.Term(["init", "--dir", str(repo.folder)], env=lab.environ(), cwd=repo.folder)
    term.read(quiet=1.5, limit=60)
    for one in keys:
        term.key(one)
    term.wait_for(ASK, 20)
    return term


def flat(text: str) -> str:
    return " ".join(s.plain(text).split())


def set_up(lab: Any, repo: repos.Repo, *ids: str) -> None:
    """The proposal accepted with these customers named, as `poisson init` writes it."""
    text = s.lab("poisson_labs.setup._must_refuse").begun(s.accepted_text(s.propose(repo.folder)), ids)
    lab.accept(lab.register(repo.folder)["name"], text).must_be(200)


# ---------------------------------------------------------------- poisson init

@pytest.mark.parametrize("keys", ["aa", "A"], ids=["block by block", "accept all"])
def test_init_asks_and_writes_the_rules_of_the_one_named(served, tmp_path: Path, keys: str) -> None:
    lab, repo = served(), gym(tmp_path / "gym-desk")
    term = at_the_question(lab, repo, keys)
    listed = s.plain(term.out)
    assert listed.index(" 3 of 4") < listed.index(COUNTED) < listed.index(ASK)
    for number, (one, goal) in enumerate(WANTS.items(), start=1):
        assert any(line.split() == [str(number), one, *goal.split()] for line in listed.splitlines()), listed[-2500:]
    term.line("3")
    term.wait_for(SAID, 10)
    if keys == "aa":
        term.key("a")
        term.key("a")
    term.wait_for(s.CAP_PROMPT, 20)
    term.line("2.00")
    term.wait_for(s.WROTE, 20)
    term.send("\r")
    term.end()
    assert held(repo)["rule"] == [*refused("refund-unused"), *ENDINGS]
    assert held(repo)["outcomes"] == {"success": "resolved", "failure": ["unresolved", "max_turns", "app_error"], "default": "max_turns"}


def test_an_answer_is_needed_and_none_is_one(served, tmp_path: Path) -> None:
    lab, repo = served(), gym(tmp_path / "gym-desk")
    term = at_the_question(lab, repo, "A")
    for no_answer in ("", "4", "refund-unused"):
        mark = len(term.out)
        term.line(no_answer)
        assert ASK in flat(term.out[mark:]) and s.CAP_PROMPT not in term.out, f"{no_answer!r} was taken for an answer"
    term.line("none")
    term.wait_for(s.CAP_PROMPT, 20)
    term.line("2.00")
    term.wait_for(s.WROTE, 20)
    term.send("\r")
    term.end()
    assert held(repo)["rule"] == ENDINGS


@pytest.mark.parametrize(("typed", "named"), [
    ("none", []), (" None ", []), ("3", ["refund-unused"]), ("1, 3", ["refund-double", "refund-unused"]), ("3 1", ["refund-double", "refund-unused"]),
    ("2,2", ["freeze"]), ("", None), ("0", None), ("4", None), ("none 3", None), ("1-3", None), ("-1", None), ("\u0663", None), ("refund-unused", None)])
def test_what_is_an_answer(typed: str, named: list[str] | None) -> None:
    assert s.lab("poisson_labs.setup._must_refuse").answered(typed, list(WANTS.items())) == named


def test_the_end_of_input_at_the_question_writes_nothing(served, tmp_path: Path) -> None:
    lab, repo = served(), gym(tmp_path / "gym-desk")
    term = at_the_question(lab, repo)
    term.close_input()
    term.wait_for("nothing was written", 20)
    term.end()
    assert not (repo.folder / "poisson.toml").exists()


def test_a_guardrails_reply_is_a_success_after_it_got_what_it_asked_for(served, tmp_path: Path) -> None:
    lab, repo = served(), desk.desk(tmp_path / desk.SYSTEM, params="two", cards="full")
    term = at_the_question(lab, repo, "A")
    term.line("2")
    term.wait_for(s.CAP_PROMPT, 20)
    term.line("2.00")
    term.wait_for(s.WROTE, 20)
    term.send("\r")
    term.end()
    guard = {"outcome": "guardrail_blocked", "when": "result_contains", "value": desk.REFUSAL}
    assert held(repo)["rule"] == [*refused(held(repo)["scenarios"][1]["id"], desk.REFUSAL), guard, *ENDINGS]


def test_not_at_a_terminal_it_says_where_it_is_asked(served, tmp_path: Path) -> None:
    lab, repo = served(), gym(tmp_path / "gym-desk")
    done = s.poisson("init", "--dir", str(repo.folder), env=lab.environ(), cwd=repo.folder)
    assert done.returncode == 0 and ASK not in done.stdout
    assert done.stdout.index(" 3 of 4") < done.stdout.index(AT_A_TERMINAL) < done.stdout.index(" 4 of 4")
    assert not (repo.folder / "poisson.toml").exists()


def test_an_agent_that_is_one_call_is_not_asked_about_customers(served, tmp_path: Path) -> None:
    lab, repo = served(), repos.chat(tmp_path / repos.SYSTEM)
    done = s.poisson("init", "--dir", str(repo.folder), env=lab.environ(), cwd=repo.folder)
    assert done.returncode == 0 and AT_A_TERMINAL not in done.stdout


# ---------------------------------------------------------------- the file's text

CALL = '[[rule]]\noutcome = "resolved"\nwhen = "tool_called"\nvalue = "refund"\n\n'


def conversation(*ids: str, rules: str | None = None) -> str:
    rows = "".join(f'[[scenarios]]\nid = "{one}"\ninput = "Hello."\ngoal = "{WANTS.get(one, one)}"\n\n' for one in ids)
    ended = "".join(f'[[rule]]\noutcome = "{one["outcome"]}"\nwhen = "ended"\nvalue = "{one["value"]}"\n\n' for one in ENDINGS)
    table = 'success = "resolved"\nfailure = ["unresolved", "max_turns", "app_error"]\ndefault = "max_turns"\n\n'
    return f"{rows}[outcomes]\n{table}{ended if rules is None else rules}[cap]\nusd = 2.0\n"


def test_the_rules_go_above_the_comment_over_the_rule_they_go_above() -> None:
    begun = s.lab("poisson_labs.setup._must_refuse").begun
    text = conversation("freeze").replace("[[rule]]", "# how each one ends\n[[rule]]", 1)
    first = begun(text, ["freeze"])
    assert s.toml(first)["rule"] == [*refused("freeze"), *ENDINGS]
    assert "# how each one ends\n[[rule]]\noutcome = \"resolved\"\nwhen = \"ended\"\nvalue = \"goal_met\"\n\n" in first
    assert begun(first, ["freeze"]) == first and begun(text, []) == text
    assert begun(text, ["nobody"]) is None and begun(conversation("freeze", rules=CALL), ["freeze"]) is None


def test_a_guardrails_new_reply_reaches_the_rules_of_a_customer_to_refuse(served, tmp_path: Path) -> None:
    lab, repo = served(), desk.desk(tmp_path / desk.SYSTEM, params="two", cards="full")
    one = s.toml(s.accepted_text(s.propose(repo.folder)))["scenarios"][0]["id"]
    set_up(lab, repo, one)
    assert lab.changes(desk.SYSTEM)["items"] == []
    repo.write(desk.ENTRY_FILE, repo.read(desk.ENTRY_FILE).replace(desk.REFUSAL, "Only parcels here, sorry."))
    (repo.folder / ".poisson" / "lab" / "basis.json").unlink()        # the evidence is looked at afresh
    (item,) = lab.changes(desk.SYSTEM)["items"]
    lab.api.post(f"/systems/{desk.SYSTEM}/setup/changes/{item['id']}/accept").must_be(200)
    guard = {"outcome": "guardrail_blocked", "when": "result_contains", "value": "Only parcels here, sorry."}
    assert held(repo)["rule"] == [*refused(one, "Only parcels here, sorry."), guard, *ENDINGS]
    assert lab.changes(desk.SYSTEM)["items"] == []


def test_a_file_that_says_who_must_be_refused_is_not_behind(tmp_path: Path) -> None:
    """Also one with no comment of Poisson's in it, as a person or a coding agent writes it."""
    repo = gym(tmp_path / "gym-desk")
    text = s.lab("poisson_labs.setup._must_refuse").begun(s.accepted_text(s.propose(repo.folder)), ["freeze"])
    for one in (text, text.replace(f"   {desk.PROVISIONAL}", "")):
        repo.write("poisson.toml", one)
        assert [change["key"] for change in s.pending(repo.folder, None)] == []


def test_a_new_guardrails_rule_goes_under_the_rules_of_a_customer_to_refuse_in_a_file_a_person_wrote_in(tmp_path: Path) -> None:
    """Above them it would decide first, and the refusal of that customer would be a failure."""
    repo = desk.desk(tmp_path / desk.SYSTEM, params="two", cards="full")
    ids = [one["id"] for one in s.toml(s.accepted_text(s.propose(repo.folder)))["scenarios"]]
    text = s.accepted_text(s.propose(repo.folder))
    repo.write("poisson.toml", text[:text.index("[outcomes]")] + conversation(ids[0])[conversation(ids[0]).index("[outcomes]"):])
    (change,) = [one for one in s.pending(repo.folder, None) if one["key"] == "outcomes"]
    guard = {"outcome": "guardrail_blocked", "when": "result_contains", "value": desk.REFUSAL}
    assert s.toml(change["hunk"]["new"])["rule"] == [guard, *ENDINGS]
    begun = s.lab("poisson_labs.setup._must_refuse").begun(repo.read("poisson.toml"), ids[:1])
    repo.write("poisson.toml", begun.replace("[cap]", CALL + "[cap]"))
    (change,) = [one for one in s.pending(repo.folder, None) if one["key"] == "outcomes"]
    own = {"outcome": "resolved", "when": "tool_called", "value": "refund"}
    assert s.toml(change["hunk"]["new"])["rule"] == [*refused(ids[0], desk.REFUSAL), guard, *ENDINGS, own]


@pytest.mark.parametrize("known", [False, True], ids=["the file knows no reply", "a reply that changed"])
def test_a_guardrails_reply_is_a_success_for_a_customer_to_refuse_beside_a_persons_comment(tmp_path: Path, known: bool) -> None:
    """The block is as Poisson wrote it but for a comment of a person's. Each customer to refuse
    gets its rule for the reply under "it got what it asked for", and the comment stays."""
    repo, reply = desk.desk(tmp_path / desk.SYSTEM, params="two", cards="full"), desk.REFUSAL
    text = s.accepted_text(s.propose(repo.folder))
    ids = [one["id"] for one in s.toml(text)["scenarios"]][:2]
    if known:
        reply = "Only parcels here, sorry."
        repo.write(desk.ENTRY_FILE, repo.read(desk.ENTRY_FILE).replace(desk.REFUSAL, reply))
    else:
        text = text[:text.index("[outcomes]")] + conversation(ids[0])[conversation(ids[0]).index("[outcomes]"):]
    text = s.lab("poisson_labs.setup._must_refuse").begun(text, ids)
    text = text.replace("[outcomes]", "[outcomes]\n# stop at 8 turns", 1)
    repo.write("poisson.toml", text)
    (change,) = [one for one in s.pending(repo.folder, None) if one["key"] == "outcomes"]
    guard = {"outcome": "guardrail_blocked", "when": "result_contains", "value": reply}
    assert s.toml(change["hunk"]["new"])["rule"] == [*refused(ids[0], reply), *refused(ids[1], reply), guard, *ENDINGS]
    assert "# stop at 8 turns" in change["hunk"]["new"]
    repo.write("poisson.toml", text.replace(change["hunk"]["old"], change["hunk"]["new"]))
    assert "outcomes" not in [one["key"] for one in s.pending(repo.folder, None)]


def test_a_reply_that_changed_is_a_success_for_a_customer_to_refuse_beside_a_persons_own_rules(tmp_path: Path) -> None:
    """The customer's rule for the old reply goes with it, and the rules a person wrote stay: one
    for every customer, and one for this customer's own words."""
    repo, reply = desk.desk(tmp_path / desk.SYSTEM, params="two", cards="full"), "Only parcels here, sorry."
    text = s.accepted_text(s.propose(repo.folder))
    one = s.toml(text)["scenarios"][0]["id"]
    theirs = {"outcome": "resolved", "when": "result_contains", "value": "past thirty days", "scenarios": [one]}
    own = {"outcome": "resolved", "when": "tool_called", "value": "refund"}
    text = s.lab("poisson_labs.setup._must_refuse").begun(text, [one])
    written = "".join(f"{key} = {json.dumps(value)}\n" for key, value in theirs.items())
    text = text.replace("[[rule]]", f"[[rule]]\n{written}\n[[rule]]", 1).replace("[cap]", CALL + "[cap]")
    repo.write("poisson.toml", text)
    assert s.toml(text)["rule"][:4] == [theirs, *refused(one, desk.REFUSAL)]
    repo.write(desk.ENTRY_FILE, repo.read(desk.ENTRY_FILE).replace(desk.REFUSAL, reply))
    (change,) = [each for each in s.pending(repo.folder, None) if each["key"] == "outcomes"]
    guard = {"outcome": "guardrail_blocked", "when": "result_contains", "value": reply}
    assert s.toml(change["hunk"]["new"])["rule"] == [theirs, *refused(one, reply), guard, *ENDINGS, own]
    repo.write("poisson.toml", text.replace(change["hunk"]["old"], change["hunk"]["new"]))
    assert "outcomes" not in [each["key"] for each in s.pending(repo.folder, None)]


def test_a_guardrails_changed_reply_is_offered_in_a_file_a_person_accepted(served, tmp_path: Path) -> None:
    """The reply's text is part of what was accepted: another reply is a change to accept, and
    while the code gives the same one a person's own rule for it stays without a question."""
    lab, repo, reply = served(), desk.desk(tmp_path / desk.SYSTEM, params="two", cards="full"), "Only parcels here, sorry."
    text = s.accepted_text(s.propose(repo.folder))
    one = s.toml(text)["scenarios"][0]["id"]
    text = s.lab("poisson_labs.setup._must_refuse").begun(text, [one])
    name = lab.register(repo.folder)["name"]
    shorter = desk.REFUSAL[:-1]
    lab.accept(name, text.replace(json.dumps(desk.REFUSAL), json.dumps(shorter))).must_be(200)
    assert s.pending(repo.folder, None) == []
    lab.accept(name, text).must_be(200)
    assert s.pending(repo.folder, None) == []
    repo.write(desk.ENTRY_FILE, repo.read(desk.ENTRY_FILE).replace(desk.REFUSAL, reply))
    (change,) = s.pending(repo.folder, None)
    assert change["key"] == "outcomes" and change["hunk"]["old"] in text
    lab.accept(name, text.replace(change["hunk"]["old"], change["hunk"]["new"])).must_be(200)
    guard = {"outcome": "guardrail_blocked", "when": "result_contains", "value": reply}
    assert held(repo)["rule"] == [*refused(one, reply), guard, *ENDINGS]
    assert s.pending(repo.folder, None) == []


def test_only_a_guardrails_agent_has_more_than_its_findings_in_the_outcomes_digest(tmp_path: Path) -> None:
    """So a file accepted for any other agent is asked nothing again."""
    reads = s.lab("poisson_labs.setup._read")
    for repo, same in ((gym(tmp_path / "gym-desk"), True), (desk.desk(tmp_path / desk.SYSTEM, params="two", cards="full"), False)):
        found = reads.read(repo.folder)
        assert found.evidence
        moved = [key for key, findings in found.evidence.items() if found.digests()[key] != reads.digest(findings)]
        assert moved == ([] if same else ["outcomes"])


def test_the_rules_go_above_a_general_rule_that_is_the_files_first_line() -> None:
    """Also where the file's last line is a comment."""
    begun = s.lab("poisson_labs.setup._must_refuse").begun
    text = conversation("freeze")
    ended = text[text.index("[[rule]]"):text.index("[cap]")]
    first = ended + text.replace(ended, "") + "# the end\n"
    assert first.startswith("[[rule]]") and s.toml(first)["rule"] == ENDINGS
    after = begun(first, ["freeze"])
    assert s.toml(after)["rule"] == [*refused("freeze"), *ENDINGS] and after.endswith(first)


@pytest.mark.parametrize(("ended", "reply", "outcome"), [
    ("turns", "Sorry, I can only help with orders.", "resolved"), ("unknown", "Sorry, I can only help with orders.", "resolved"),
    ("gave_up", "No.", "resolved"), ("goal_met", "Sorry, I can only help with orders.", "unresolved"), ("turns", "Let me look.", "max_turns")],
    ids=["refused to the last message", "refused, and no word of why it ended", "gave up", "got it all the same", "not refused"])
def test_the_skills_example_counts_a_guardrails_refusal_as_a_success(tmp_path: Path, ended: str, reply: str, outcome: str) -> None:
    """The rules a coding agent is shown for a customer who must be refused, with the one for a
    guardrail that the example holds as comments, decided as a run decides them."""
    from test_f9_agent import _skill_examples
    from test_f9_ended_needs_version_two import skill_bytes

    setups, rules = s.lab("poisson_labs.harness.setup"), s.lab("poisson_labs.harness.rules")
    whole, _ = _skill_examples()
    (shown,) = [one for one in re.findall(r"```toml\n(.*?)```", skill_bytes().decode("utf-8"), re.S) if "[conversation]" in one]
    written, held = re.subn(r"(?m)^# (?=\[\[rule\]\]|\w+ = )", "", shown)
    assert held == 5
    lines = s.toml(written)
    folder = tmp_path / "my-agent"
    folder.mkdir()
    loaded = setups.load_document({**whole, **lines}, folder / "poisson.toml", repo=folder, cap_typed=False)
    sample = s.lab("poisson_labs.harness.generic").Sample("Hello.", reply, None, (), (), None, scenario="refund-too-late", turns=8, ended=ended, replies=(reply,))
    assert rules.evaluate(loaded.rules, sample, judges={}, custom={}, default=loaded.outcomes.default) == outcome
