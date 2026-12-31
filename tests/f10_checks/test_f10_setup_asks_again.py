"""`poisson github setup` keeps the answers it has, says why it asks for the branch, and says how
to keep a stranger's pull request off the runner.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

import f10_support as s
import f10_text as t

pytestmark = pytest.mark.workflow
NO_DEFAULT = "The month's cap has no default. Type an amount in dollars, like 40.00."
WHICH = "This checkout does not say which branch is the default one. Which is it?"
FORKS = ("If this repo is public: in Settings, Actions, General, choose \"Require approval for all external contributors\". "
         "Without it, a pull request from a fork can run steps of its own on your runner.")


def flat(said: str) -> str:
    return re.sub(r"\s+", " ", said)


def written(repo: Path) -> str:
    return (repo / t.WORKFLOW_PATH).read_text(encoding="utf-8")


# ---------------------------------------------------------------- the month's cap

def test_enter_at_the_months_cap_asks_again_and_keeps_the_answers(tmp_path: Path) -> None:
    repo = s.checkout_for_setup(tmp_path)
    asked = s.setup(repo, {"labels": "self-hosted, gpu", "cap": "3.25", "month": ["", "", "65.50"]})
    assert asked.order == ["labels", "cap", "month", "month", "month", "push", "keys", "write"]
    assert flat(asked.out).count(NO_DEFAULT) == 2 and asked.code == 0
    held = t.settings_of(written(repo))
    assert (held["POISSON_CAP_USD"], held["POISSON_MONTH_CAP_USD"]) == (["3.25"], ["65.50"])
    assert "runs-on: [self-hosted, gpu]" in written(repo)


def test_the_end_of_input_at_the_months_cap_still_ends_setup(tmp_path: Path) -> None:
    repo = s.checkout_for_setup(tmp_path)
    done = s.piped(repo, "\n2.00\n\n\n")
    assert done.returncode == 1 and done.stdout.rstrip().endswith("Nothing was written.")
    assert done.stdout.count(NO_DEFAULT) == 2 and not (repo / ".github").exists()


# ---------------------------------------------------------------- the default branch

@pytest.mark.parametrize("current", ["main", "trunk"])
def test_the_branch_question_says_why_and_enter_takes_the_current_branch(tmp_path: Path, current: str) -> None:
    repo = s.checkout_for_setup(tmp_path, remote=False)
    s.git(repo, "checkout", "-q", "-B", current)
    asked = s.setup(repo, {"branch": "", "push": "y"})
    assert asked.order.count("branch") == 1
    assert flat(asked.text_of("branch")).rstrip().endswith(f"{WHICH} [{current}]")
    assert t.PUSH_LINE.findall(written(repo)) == [current]


def test_a_branch_typed_is_taken_over_the_current_one(tmp_path: Path) -> None:
    repo = s.checkout_for_setup(tmp_path, remote=False)
    s.setup(repo, {"branch": "release", "push": "y"})
    assert t.PUSH_LINE.findall(written(repo)) == ["release"]


def test_on_no_branch_it_offers_none_and_enter_asks_again(tmp_path: Path) -> None:
    repo = s.checkout_for_setup(tmp_path, remote=False)
    s.git(repo, "checkout", "-q", "--detach")
    asked = s.setup(repo, {"branch": ["", "main"], "push": "y"})
    assert asked.order.count("branch") == 2
    assert flat(asked.text_of("branch")).rstrip().endswith(WHICH) and "HEAD" not in asked.text_of("branch")
    assert t.PUSH_LINE.findall(written(repo)) == ["main"]


def test_a_checkout_that_says_its_default_branch_is_not_asked(tmp_path: Path) -> None:
    asked = s.setup(s.checkout_for_setup(tmp_path))
    assert "branch" not in asked.order and WHICH not in flat(asked.out)


# ---------------------------------------------------------------- what it says after the y

def test_it_names_the_setting_that_keeps_a_strangers_steps_off_the_runner(tmp_path: Path) -> None:
    repo = s.checkout_for_setup(tmp_path)
    before, after = s.setup(repo).out.split(t.WRITE_IT)
    assert FORKS in flat(after) and FORKS not in flat(before)
    assert after.rstrip().splitlines()[-1] == "Nothing else was written, and nothing was committed."


def test_it_does_not_name_the_setting_when_nothing_is_written(tmp_path: Path) -> None:
    repo = s.checkout_for_setup(tmp_path)
    assert FORKS not in flat(s.setup(repo, write="").out)
