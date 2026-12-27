"""When an agent's fixed replies change, `poisson setup` places the change in `poisson.toml`.

The change takes out the rule of a reply the code no longer gives and adds one for the new reply.
What a person wrote in the block stays: their rules, what they named the success, their comments.
Where that cannot be done, the lab says that it could not place the change and writes nothing.

Every repo here is made up, and nothing of one is run.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import f9_repos as repos
import f9_support as s
import pytest

OUTCOMES = "the outcomes the entry can end with are not the ones poisson.toml holds."


def shop(tmp_path: Path) -> tuple[repos.Repo, str]:
    """The shop's agent, which returns "resolved" or "escalated" or raises, with its setup file as
    `init` writes it and never accepted through the lab."""
    repo = repos.chat(tmp_path / repos.SYSTEM)
    text = s.accepted_text(s.propose(repo.folder))
    repo.write("poisson.toml", text)
    assert change(repo.folder) is None
    return repo, text


def now_returns(repo: repos.Repo, old: str, new: str) -> None:
    repo.write("agent/app.py", repo.read("agent/app.py").replace(f'"{old}"', f'"{new}"'))


def change(folder: Path) -> dict[str, Any] | None:
    held = [one for one in s.pending(folder, None) if one["key"] == "outcomes"]
    assert len(held) < 2
    return held[0] if held else None


def placed(repo: repos.Repo) -> str:
    """The file with the change of the outcomes accepted; a run's loader takes it, and the block
    alone is different."""
    held, text = change(repo.folder), repo.read("poisson.toml")
    assert held is not None and held["hunk"] is not None, held and held["evidence"][0]
    assert text.count(held["hunk"]["old"]) == 1
    after = text.replace(held["hunk"]["old"], held["hunk"]["new"], 1)
    apart = ("outcomes", "rule")
    assert {k: v for k, v in s.toml(text).items() if k not in apart} == {k: v for k, v in s.toml(after).items() if k not in apart}
    repo.write("poisson.toml", after)
    s.lab("poisson_labs.harness.setup").load_setup(repo.folder / "poisson.toml", repo=repo.folder)
    assert OUTCOMES in held["evidence"][0]["value"] and held["alters"] == "meaning"
    return after


def not_placed(repo: repos.Repo) -> dict[str, Any]:
    held = change(repo.folder)
    assert held is not None and held["hunk"] is None
    assert held["evidence"][0]["value"] == s.NOT_PLACED and held["evidence"][1]["value"].endswith(OUTCOMES)
    return held


def test_a_changed_reply_is_placed_in_a_file_as_init_wrote_it(tmp_path: Path) -> None:
    repo, text = shop(tmp_path)
    now_returns(repo, "escalated", "handed_over")
    after = placed(repo)
    fresh = s.accepted_text(s.propose(repo.folder))
    assert "handed_over" in fresh and after == fresh != text, "the file is not the one init would write now"
    assert change(repo.folder) is None


def test_a_reply_added_and_a_reply_taken_out_are_each_placed(tmp_path: Path) -> None:
    repo, _ = shop(tmp_path)
    app = repo.read("agent/app.py")
    repo.write("agent/app.py", app.replace('    if "lawyer"', '    if "later" in message:\n        return {"status": "waiting"}\n    if "lawyer"'))
    assert placed(repo) == s.accepted_text(s.propose(repo.folder))
    repo.write("agent/app.py", app)
    assert placed(repo) == s.accepted_text(s.propose(repo.folder))


def test_through_the_lab_the_change_is_accepted_and_nothing_more_is_asked(served: Any, tmp_path: Path) -> None:
    lab, repo = served(), repos.chat(tmp_path / repos.SYSTEM)
    lab.up(repo.folder)
    now_returns(repo, "escalated", "handed_over")
    [held] = lab.changes(repos.SYSTEM)["items"]
    assert "handed_over" in held["hunk"]
    lab.api.post(f"/systems/{repos.SYSTEM}/setup/changes/{held['id']}/accept").must_be(200)
    assert lab.changes(repos.SYSTEM)["items"] == []
    assert s.toml(repo.read("poisson.toml"))["outcomes"] == {"success": "resolved", "failure": ["handed_over"], "default": "handed_over"}


# ---------------------------------------------------------------- what a person wrote

RULE = '[[rule]]\noutcome = "promised"\nwhen = "result_contains"\nvalue = "money back"\n'


def test_a_persons_rule_and_comments_are_kept(tmp_path: Path) -> None:
    repo, text = shop(tmp_path)
    text = text.replace("[outcomes]\n", "[outcomes]\n# agreed with the desk in May\n", 1).replace(
        'failure = ["escalated"]', 'failure = ["escalated", "promised"]  # both are ours to answer for', 1)
    text = text.replace("\n[cap]", f"\n# we never promise money\n{RULE}\n[cap]", 1)
    repo.write("poisson.toml", text)
    now_returns(repo, "escalated", "handed_over")
    after = placed(repo)
    for kept in ("# agreed with the desk in May", "# both are ours to answer for", f"# we never promise money\n{RULE}"):
        assert after.count(kept) == 1, kept
    held = s.toml(after)
    assert held["outcomes"] == {"success": "resolved", "failure": ["promised", "handed_over"], "default": "handed_over"}
    assert [one["outcome"] for one in held["rule"]].count("promised") == 1
    assert "escalated" not in after


def test_a_persons_name_for_an_exception_is_kept(tmp_path: Path) -> None:
    repo, text = shop(tmp_path)
    raised = '[[rule]]\noutcome = "escalated"\nwhen = "exception"\nvalue = "Escalate"\n'
    assert raised in text
    text = text.replace(raised, raised.replace('"escalated"', '"to_a_person"')).replace('failure = ["escalated"]', 'failure = ["escalated", "to_a_person"]')
    repo.write("poisson.toml", text)
    now_returns(repo, "escalated", "handed_over")
    rules = s.toml(placed(repo))["rule"]
    assert {"outcome": "to_a_person", "when": "exception", "value": "Escalate"} in rules


@pytest.mark.parametrize("comment", ['when = "result_path_equals"  # the word support uses', "# the word support uses\n[[rule]]"],
                         ids=["on the rule", "over it"])
def test_a_comment_the_change_would_take_out_is_never_lost(tmp_path: Path, comment: str) -> None:
    """The rule of the reply that is gone carries the person's comment, so nothing is placed."""
    repo, text = shop(tmp_path)
    rule = '[[rule]]\noutcome = "escalated"\nwhen = "result_path_equals"'
    assert text.count(rule) == 1
    said = rule.replace('when = "result_path_equals"', comment) if comment.startswith("when") else rule.replace("[[rule]]", comment, 1)
    repo.write("poisson.toml", text.replace(rule, said, 1))
    now_returns(repo, "escalated", "handed_over")
    not_placed(repo)


def test_a_success_the_person_named_is_never_replaced_by_a_guess(tmp_path: Path) -> None:
    """No reply is a word for success, so the person said which one is. When that very reply is gone,
    which of the others is the success is theirs to say again."""
    repo = repos.chat(tmp_path / repos.SYSTEM)
    now_returns(repo, "resolved", "approved")
    now_returns(repo, "escalated", "denied")
    text = s.accepted_text(s.propose(repo.folder))
    at = text.index("[outcomes]\n")
    text = text[:at] + '[outcomes]\nsuccess = "approved"\nfailure = ["denied"]\ndefault = "denied"\n' + text[text.index("\n[[rule]]", at):]
    repo.write("poisson.toml", text)
    assert change(repo.folder) is None
    now_returns(repo, "denied", "refused")
    assert s.toml(placed(repo))["outcomes"] == {"success": "approved", "failure": ["refused"], "default": "refused"}
    now_returns(repo, "approved", "granted")
    not_placed(repo)


def test_with_no_word_for_success_left_the_change_is_not_placed(tmp_path: Path) -> None:
    """The file as `init` wrote it holds "resolved", and the agent now answers "approved" or "denied". A
    file that names no success is one no run loads."""
    repo, _ = shop(tmp_path)
    now_returns(repo, "resolved", "approved")
    now_returns(repo, "escalated", "denied")
    not_placed(repo)


def test_a_new_reply_that_counts_as_a_failure_is_said(tmp_path: Path) -> None:
    repo, _ = shop(tmp_path)
    now_returns(repo, "escalated", "handed_over")
    held = change(repo.folder)
    assert held is not None and 'counted as a failure until you say otherwise: "handed_over".' in held["evidence"][0]["value"]


def test_the_words_an_agent_gives_up_with_are_placed_when_they_change(tmp_path: Path) -> None:
    from test_f9_a_reply_on_giving_up import LOOP, SAID, by_hand, desk

    repo = desk(tmp_path / "desk", LOOP)
    by_hand(repo.folder, SAID + 'failure = ["I could not finish that."]\n')
    repo.write("agent.py", LOOP.replace("I could not finish that.", "I gave up."))
    after = s.toml(placed(repo))
    assert after["outcomes"] == {"success": "resolved", "default": "resolved", "failure": ["I gave up."]}
    assert after["rule"] == [{"outcome": "I gave up.", "when": "result_regex", "value": r"^I\ gave\ up\.$"}]


# ---------------------------------------------------------------- the other block with the same fault

def test_scenarios_are_placed_in_a_file_that_has_the_axis_and_no_scenario_yet(tmp_path: Path) -> None:
    repo, text = shop(tmp_path)
    start, end = text.index("[[scenarios]]"), text.index("[axes.scenario]")
    bare = text[:start] + text[end:]
    values = next(one for one in bare.splitlines() if one.startswith("values = "))
    repo.write("poisson.toml", bare.replace(values, "values = []", 1))
    [held] = [one for one in s.pending(repo.folder, None) if one["key"] == "scenarios"]
    assert held["hunk"] is not None, held["evidence"][0]
    after = repo.read("poisson.toml").replace(held["hunk"]["old"], held["hunk"]["new"], 1)
    assert s.toml(after)["scenarios"] == s.toml(text)["scenarios"] and s.toml(after)["axes"] == s.toml(text)["axes"]
